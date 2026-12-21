import base64
import binascii
import json
import re
import shutil
import socket
import sqlite3
import ssl
import sys
import threading
import unicodedata
import webbrowser
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryFile
from threading import BoundedSemaphore, Event, Thread
from time import perf_counter
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from capture import capture_link, valid_origin
from accounts import Accounts, session_token
from collection_suggestions import suggest_collection
from chat import (FOLLOW_UP, PAGE_QUERY, TOPIC_WORDS, LibraryReader, answer_question,
                  chat_configured, rank_passages, source_passages)
from deadlines import suggestions as detect_deadlines
from library_backup import MAX_ARCHIVE, RestoreUploads, read_backup, restore_backup, write_backup
from library_collections import (
    create_collection, item_memberships, list_collections, rename_collection, update_memberships,
)
from library_files import KINDS, MAX_FILE, attachment_mime, check_url
from library_workflows import clean_tags, clean_task, reminder_calendar, review_imports, unpack_item
from notifications import run_reminder_alerts
from ocr import process_next
from safe_logging import create_logger, record, route_name
from semantic import MIN_SIMILARITY, MODEL_VERSION, SemanticSearch, configured, index_next

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LIBRARY_ROOT = ContextVar("library_root", default=None)
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/sign-in.js": ("sign-in.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/share-worker.js": ("share-worker.js", "text/javascript; charset=utf-8"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/fonts/unbounded-vietnamese.woff2": ("fonts/unbounded-vietnamese.woff2", "font/woff2"),
    "/fonts/unbounded-latin-ext.woff2": ("fonts/unbounded-latin-ext.woff2", "font/woff2"),
    "/fonts/unbounded-latin.woff2": ("fonts/unbounded-latin.woff2", "font/woff2"),
    "/fonts/spacegrotesk-vietnamese.woff2": ("fonts/spacegrotesk-vietnamese.woff2", "font/woff2"),
    "/fonts/spacegrotesk-latin-ext.woff2": ("fonts/spacegrotesk-latin-ext.woff2", "font/woff2"),
    "/fonts/spacegrotesk-latin.woff2": ("fonts/spacegrotesk-latin.woff2", "font/woff2"),
}
DEFAULT_PORT = 8765
CAPTURE_ROUTE = "/api/capture/save"
STOP_WORDS = {"a", "an", "i", "it", "of", "to", "the", "my", "that", "from", "with", "saved", "find", "show", "me", "about", "for"}
SYNONYMS = [
    {"cafe", "coffee", "cafes", "coffeehouse"},
    {"job", "jobs", "career", "opening", "role", "position", "application"},
    {"recipe", "recipes", "cooking", "ingredients", "meal"},
    {"learn", "learning", "tutorial", "study", "course"},
    {"deadline", "due", "closing"},
]


@contextmanager
def connect():
    db = sqlite3.connect(data_root() / "savesense.sqlite3")
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db
    finally:
        db.close()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def data_root():
    return LIBRARY_ROOT.get() or DATA


def initialize(*, samples=True):
    data_root().mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
                note TEXT NOT NULL, url TEXT NOT NULL, filename TEXT NOT NULL,
                mime TEXT NOT NULL, file BLOB, created TEXT NOT NULL,
                sample INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                title TEXT NOT NULL, due TEXT NOT NULL, approved TEXT NOT NULL,
                completed TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS attachment_ocr (
                item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
                status TEXT NOT NULL, lease_until REAL NOT NULL DEFAULT 0,
                pages TEXT NOT NULL DEFAULT '[]', total_pages INTEGER NOT NULL DEFAULT 0,
                error TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS semantic_index (
                item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
                model_version TEXT NOT NULL, ocr_ready INTEGER NOT NULL,
                vectors BLOB NOT NULL, passages TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS suggestion_actions (
                id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                reminder_id TEXT REFERENCES reminders(id) ON DELETE CASCADE,
                action TEXT NOT NULL CHECK (action IN ('approved', 'dismissed'))
            );
            CREATE TABLE IF NOT EXISTS reminder_alerts (
                reminder_id TEXT PRIMARY KEY REFERENCES reminders(id) ON DELETE CASCADE,
                claim TEXT NOT NULL, retry_at REAL NOT NULL, delivered_at TEXT
            );
            CREATE INDEX IF NOT EXISTS open_reminders_due ON reminders(due) WHERE completed IS NULL;
            CREATE TABLE IF NOT EXISTS capture_saves (
                request_id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS link_contents (
                item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
                text TEXT NOT NULL, truncated INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS collections (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS collection_items (
                collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                PRIMARY KEY (collection_id, item_id)
            );
            CREATE INDEX IF NOT EXISTS collections_for_item ON collection_items(item_id);
        """)
        db.execute("BEGIN IMMEDIATE")
        columns = {column["name"] for column in db.execute("PRAGMA table_info(items)")}
        if "favorite" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1))")
        if "tags" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")
            db.execute("ALTER TABLE items ADD COLUMN task TEXT NOT NULL DEFAULT 'null'")
            db.execute("ALTER TABLE items ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'")
            db.execute("UPDATE items SET source = 'chrome' WHERE id IN (SELECT item_id FROM capture_saves)")
            db.execute("UPDATE items SET source = 'sample' WHERE sample")
        if "capture_issue" not in columns:
            db.execute("ALTER TABLE items ADD COLUMN capture_issue INTEGER NOT NULL DEFAULT 0 CHECK (capture_issue IN (0, 1))")
        seeded = db.execute("INSERT OR IGNORE INTO settings VALUES ('seeded')").rowcount
        if seeded and samples:
            examples = [
                ("link", "Where to find good coffee", "A shortlist of rooftop cafés and coffee spots to visit this weekend.", ""),
                ("note", "Ideas for my reading list", "Books to come back to when I want something thoughtful to read.", ""),
                ("pdf", "Design research playbook", "Interview prompts and a checklist for the next research session.", ""),
                ("screenshot", "Product designer opening", "A role to look into. Check the application deadline before applying.", ""),
                ("note", "Weeknight dinner ideas", "Three quick recipes to try. Start with the lemon pasta and make a grocery list.", ""),
                ("link", "A guide to better typography", "A reference for type scales, spacing, and building a clear visual hierarchy.", ""),
            ]
            db.executemany(
                """INSERT INTO items (id,kind,title,note,url,filename,mime,created,sample)
                   VALUES (?,?,?,?,?,'','',?,1)""",
                [(uuid4().hex, *row, now()) for row in examples],
            )


def words(value):
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in normalized if not unicodedata.combining(c)))


def search_score(item, tokens, pages, *, hybrid=False):
    title = words(item["title"])
    body = words(" ".join([*(item[key] for key in ("note", "url", "filename", "kind")), *item["tags"]]))
    title_set, body_set = set(title), set(body)
    page_words = [(page, set(words(page["text"]))) for page in pages]
    attachment_words = set().union(*(tokens_on_page for _, tokens_on_page in page_words))
    vocabulary = title_set | body_set | attachment_words
    score = 0
    matches = 0
    for token in dict.fromkeys(tokens):
        synonyms = next((group for group in SYNONYMS if token in group), set())
        if token in title_set:
            score += 8
        elif token in body_set:
            score += 4
        elif token in attachment_words:
            score += 3
        elif not synonyms.isdisjoint(vocabulary):
            score += 2
        elif len(token) >= 3 and any(word.startswith(token) for word in vocabulary):
            score += 1
        else:
            continue
        matches += 1
    phrase = " ".join(tokens)
    if phrase and phrase in " ".join(title):
        score += 12
    if not matches:
        return 0, None
    sought = set(tokens)
    page, page_score = max(
        ((page, len(vocabulary & sought)) for page, vocabulary in page_words),
        key=lambda entry: entry[1], default=(None, 0),
    )
    match = None
    if page_score:
        evidence = " ".join(page["text"].split())
        hit = next((part for part in re.finditer(r"[^\W_]+", evidence) if sought.intersection(words(part.group()))), None)
        start = max(0, hit.start() - 55) if hit else 0
        end = min(len(evidence), start + 190)
        excerpt = ("…" if start else "") + evidence[start:end].strip() + ("…" if end < len(evidence) else "")
        match = {"page": page["number"], "text": excerpt}
    lexical = score + 4 * matches
    if hybrid:
        # A single incidental word should not outweigh a coherent passage.
        # Preserve the full keyword bonus for complete matches.
        coverage = matches / len(sought)
        lexical *= coverage ** 2
    return lexical, match


def list_items(db, query, semantic=None, collection_id=None):
    tokens = [word for word in words(query) if word not in STOP_WORDS] or words(query)
    exact_lookup = len(tokens) <= 3 and any(any(char.isdigit() for char in word) for word in tokens)
    vector = semantic.query_vector(query) if semantic is not None and len(tokens) > 1 and not exact_lookup else None
    rows = db.execute("""
        SELECT items.id, kind, title, note, url, filename, mime, created, sample, favorite, tags, task,
               CASE WHEN sample THEN 'sample' ELSE items.source END AS source,
               EXISTS (SELECT 1 FROM reminders WHERE item_id = items.id AND completed IS NULL) AS open_reminder,
               EXISTS (SELECT 1 FROM reminders WHERE item_id = items.id AND completed IS NOT NULL) AS completed_reminder,
               CASE WHEN items.file IS NOT NULL THEN COALESCE(ocr.status, 'pending') END AS ocr_status,
               CASE WHEN ? THEN ocr.pages END AS ocr_pages,
               CASE WHEN ? THEN link.text END AS link_text,
               link.item_id IS NOT NULL AS page_text_saved,
               sem.item_id IS NOT NULL AND sem.ocr_ready = CASE WHEN ocr.status = 'ready' THEN 1 ELSE 0 END AS sem_ready,
               CASE WHEN ? THEN sem.vectors END AS sem_vectors,
               CASE WHEN ? THEN sem.passages END AS sem_passages
        FROM items LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
        LEFT JOIN link_contents AS link ON link.item_id = items.id
        LEFT JOIN semantic_index AS sem ON sem.item_id = items.id AND sem.model_version = ?
        WHERE ? IS NULL OR EXISTS (
            SELECT 1 FROM collection_items WHERE collection_id = ? AND item_id = items.id
        )
        ORDER BY created DESC, items.rowid ASC
    """, (bool(query), bool(query), vector is not None, vector is not None, MODEL_VERSION,
          collection_id, collection_id))
    results = []
    indexing = False
    semantic_indexing = False
    for row in rows:
        item = unpack_item(row)
        indexing |= item["ocr_status"] == "pending"
        raw_pages = item.pop("ocr_pages")
        page_text = item.pop("link_text")
        sem_ready = item.pop("sem_ready")
        semantic_indexing |= semantic is not None and not sem_ready
        stored_vectors = item.pop("sem_vectors")
        stored_passages = item.pop("sem_passages")
        if query:
            passages = json.loads(raw_pages) if raw_pages else []
            if page_text:
                passages.append({"number": None, "text": page_text})
            score, match = search_score(item, tokens, passages, hybrid=vector is not None)
            similarity, related = 0, None
            if vector is not None and sem_ready and stored_vectors:
                similarity, related = semantic.best_match(vector, stored_vectors, json.loads(stored_passages))
            if not score and similarity < MIN_SIMILARITY:
                continue
            if match:
                item["page_match" if item["kind"] == "link" else "ocr_match"] = match
            elif related and similarity >= MIN_SIMILARITY and (
                not score or related["page"] is not None or related.get("source") == "web"
            ):
                item["semantic_match"] = related
            related_only = not score
            score = score * 0.06 + max(0, similarity)
        else:
            score, related_only = 0, False
        results.append((score, related_only, item))
    results.sort(key=lambda row: row[0], reverse=True)
    items = []
    related_count = 0
    for _, related_only, item in results:
        if related_only:
            related_count += 1
            if related_count > 8:
                continue
        items.append(item)
    tag_rows = db.execute("SELECT DISTINCT tags FROM items")
    tags = sorted({tag for row in tag_rows for tag in json.loads(row["tags"])}, key=str.casefold)
    return {"items": items, "tags": tags, "indexing": indexing, "semantic_indexing": semantic_indexing}


def find_item(db, item_id, collection_id=None):
    return db.execute("""
        SELECT items.id, kind, title, note, url, filename, mime, created, sample, favorite, tags, task,
               CASE WHEN sample THEN 'sample' ELSE items.source END AS source,
               CASE WHEN items.file IS NOT NULL THEN COALESCE(ocr.status, 'pending') END AS ocr_status,
               link.item_id IS NOT NULL AS page_text_saved
        FROM items LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
        LEFT JOIN link_contents AS link ON link.item_id = items.id
        WHERE items.id = ? AND (? IS NULL OR EXISTS (
            SELECT 1 FROM collection_items WHERE collection_id = ? AND item_id = items.id
        ))
    """, (item_id, collection_id, collection_id)).fetchone()


def ask_library(db, payload, semantic, reader):
    question = field(payload, "question", 400, True)
    collection_id = field(payload, "collection_id", 32) or None
    scope = field(payload, "item_id", 32)
    previous = field(payload, "previous_item", 32)
    if collection_id and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone():
        raise ValueError("This collection no longer exists. Choose another Ask scope.")
    scoped_item = find_item(db, scope, collection_id) if scope else None
    if scope and scoped_item is None:
        if collection_id:
            raise ValueError("This saved item is unavailable in the selected collection.")
        raise ValueError("This saved item is no longer available. Clear the item filter to search your library.")
    page_request = PAGE_QUERY.search(question)
    requested_page = int(page_request.group(1)) if page_request else None
    page_excerpt = requested_page is not None and re.search(
        r"^(?:show|read|quote)\b|\b(?:text|say|says|written|printed|phrase)\b", question, re.IGNORECASE
    )
    if scoped_item:
        candidates = [dict(scoped_item)]
    else:
        candidates = list_items(db, question, semantic, collection_id)["items"][:10]
        prior = find_item(db, previous, collection_id) if previous and FOLLOW_UP.search(question) else None
        if prior:
            candidates = [dict(prior)] + [candidate for candidate in candidates if candidate["id"] != previous]

    passages = []
    topic = set(words(question)) - TOPIC_WORDS
    for position, item in enumerate(candidates):
        row = db.execute("SELECT pages FROM attachment_ocr WHERE item_id = ? AND status = 'ready'", (item["id"],)).fetchone()
        pages = json.loads(row["pages"]) if row else []
        if item.get("page_text_saved"):
            web = db.execute("SELECT text FROM link_contents WHERE item_id = ?", (item["id"],)).fetchone()
            if web:
                pages.append({"number": None, "text": web["text"]})
        likely_page = (item.get("ocr_match") or item.get("semantic_match") or {}).get("page")
        for page, text, origin in source_passages(item, pages, requested_page):
            priority = 0.30 / (position + 1) + (0.24 if likely_page and page == likely_page else 0)
            passages.append({"item_id": item["id"], "title": item["title"], "kind": item["kind"],
                             "page": page, "text": text, "origin": origin, "priority": priority,
                             "overlap": len(topic.intersection(words(text)))})
    # Bound model work while favoring the strongest evidence from each retrieved item.
    passages.sort(key=lambda source: source["overlap"] + source["priority"], reverse=True)
    ranked = rank_passages(question, passages[:48], words, semantic)
    return answer_question(question, ranked, reader, page_excerpt, collection_scoped=bool(collection_id))


def compare_collections(db, payload, semantic, reader):
    question = field(payload, "question", 400, True)
    left = field(payload, "left_collection_id", 32)
    right = field(payload, "right_collection_id", 32)
    if not left or not right or left == right:
        raise ValueError("Choose two different collections to compare.")
    collections = {row["id"]: dict(row) for row in db.execute(
        "SELECT id, name FROM collections WHERE id IN (?, ?)", (left, right)
    )}
    if len(collections) != 2:
        raise ValueError("A selected collection no longer exists. Choose another collection.")
    response = {}
    for side, collection_id in (("left", left), ("right", right)):
        result = ask_library(db, {
            "question": question, "collection_id": collection_id,
            "previous_item": field(payload, f"previous_{side}_item", 32),
        }, semantic, reader)
        response[side] = {**result, "collection": collections[collection_id]}
    return response


def field(payload, name, limit, required=False):
    value = payload.get(name, "")
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError(f"{name.capitalize()} must be at most {limit} characters.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"Enter a {name}.")
    return value


def review_collection(db, payload, semantic, allow_preferred=False):
    draft = {
        "title": field(payload, "title", 500, True),
        "note": field(payload, "note", 20000),
        "filename": field(payload, "filename", 255),
        "page_text": field(payload, "page_text", 50_000),
        "preferred_id": field(payload, "preferred_id", 32) if allow_preferred else "",
    }
    return suggest_collection(db, draft, words, semantic)


def create_item(db, payload, title_limit=150, source="manual"):
    kind = field(payload, "kind", 20, True)
    if kind not in KINDS:
        raise ValueError("Choose a supported item type.")
    title = field(payload, "title", title_limit, True)
    note = field(payload, "note", 20000, kind == "note")
    url = ""
    page_text = ""
    filename = mime = ""
    attachment = None
    if kind == "link":
        url = check_url(field(payload, "url", 2048, True))
        page_text = field(payload, "page_text", 50_000)
    if kind in {"screenshot", "pdf"}:
        filename, mime, attachment = parse_attachment(kind, payload)
    item_id = uuid4().hex
    db.execute(
        """INSERT INTO items (id,kind,title,note,url,filename,mime,file,created,source)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (item_id, kind, title, note, url, filename, mime, attachment, now(), source),
    )
    if page_text:
        db.execute("INSERT INTO link_contents VALUES (?, ?, ?)", (
            item_id, page_text, int(payload.get("page_text_truncated") is True),
        ))
    elif source == "chrome" and payload.get("page_text_requested") is True:
        db.execute("UPDATE items SET capture_issue = 1 WHERE id = ?", (item_id,))
    return {"id": item_id}


def parse_attachment(kind, payload):
    filename = re.split(r"[/\\]", field(payload, "filename", 255, True))[-1]
    if not filename or any(ord(c) < 32 for c in filename):
        raise ValueError("Choose a file with a valid name.")
    encoded = field(payload, "file", (MAX_FILE + 2) // 3 * 4, True)
    try:
        attachment = base64.b64decode(encoded, validate=True)
    except binascii.Error as exc:
        raise ValueError("The attachment could not be read.") from exc
    if len(attachment) > MAX_FILE:
        raise ValueError("Choose a file under 8 MB.")
    mime = attachment_mime(kind, attachment)
    if not mime:
        raise ValueError("Choose a PDF." if kind == "pdf" else "Choose a PNG, JPEG, or WebP image.")
    return filename, mime, attachment


def edit_item(db, item_id, payload):
    db.execute("BEGIN IMMEDIATE")
    original = find_item(db, item_id)
    if original is None:
        return None
    kind = original["kind"]
    title = field(payload, "title", 500, True)
    note = field(payload, "note", 20000, kind == "note")
    url = original["url"]
    if kind == "link":
        url = field(payload, "url", 2048)
        if url or not original["sample"]:
            check_url(url)
        if url != original["url"]:
            db.execute("DELETE FROM link_contents WHERE item_id = ?", (item_id,))
            db.execute("UPDATE items SET capture_issue = 0 WHERE id = ?", (item_id,))
    if kind in {"pdf", "screenshot"} and payload.get("file"):
        filename, mime, attachment = parse_attachment(kind, payload)
        db.execute("UPDATE items SET filename = ?, mime = ?, file = ? WHERE id = ?",
                   (filename, mime, attachment, item_id))
        db.execute("DELETE FROM attachment_ocr WHERE item_id = ?", (item_id,))
    db.execute("UPDATE items SET title = ?, note = ?, url = ? WHERE id = ?", (title, note, url, item_id))
    db.execute("DELETE FROM semantic_index WHERE item_id = ?", (item_id,))
    return unpack_item(find_item(db, item_id))


def approve_reminder(db, payload):
    item_id = field(payload, "item_id", 32, True)
    title = field(payload, "title", 150, True)
    try:
        due = datetime.fromisoformat(field(payload, "due", 40, True))
        if due.utcoffset() is None:
            raise ValueError
        due = due.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("Choose a valid reminder date and time.") from exc
    if due <= datetime.now(timezone.utc):
        raise ValueError("Choose a time in the future.")
    if not db.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
        raise ValueError("This saved item is no longer available.")
    reminder_id = uuid4().hex
    db.execute(
        "INSERT INTO reminders VALUES (?,?,?,?,?,NULL)",
        (reminder_id, item_id, title, due.isoformat(timespec="seconds"), now()),
    )
    return {"id": reminder_id}


def list_deadlines(db, item_id=None):
    selection = "WHERE items.id = ?" if item_id else ""
    rows = db.execute(f"""
        SELECT items.id, kind, title, note, ocr.pages FROM items
        LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id AND ocr.status = 'ready'
        {selection} ORDER BY items.created DESC, items.rowid ASC
    """, (item_id,) if item_id else ())
    acted = {row["id"] for row in db.execute("SELECT id FROM suggestion_actions")}
    return [
        suggestion for item in rows
        for suggestion in detect_deadlines(item, json.loads(item["pages"] or "[]"))
        if suggestion["id"] not in acted
    ]


def handle_deadline(db, item_id, suggestion_id, payload=None):
    # One transaction covers approval and creation, including repeat submissions.
    db.execute("BEGIN IMMEDIATE")
    previous = db.execute(
        "SELECT action, reminder_id FROM suggestion_actions WHERE id = ? AND item_id = ?",
        (suggestion_id, item_id),
    ).fetchone()
    if previous:
        if payload is not None and previous["action"] == "approved":
            return {"id": previous["reminder_id"]}
        if payload is None and previous["action"] == "dismissed":
            return {"ok": True}
        raise ValueError("This suggestion has already been reviewed.")
    if not any(suggestion["id"] == suggestion_id for suggestion in list_deadlines(db, item_id)):
        raise ValueError("This deadline suggestion is no longer available.")
    if payload is None:
        db.execute("INSERT INTO suggestion_actions VALUES (?, ?, NULL, 'dismissed')", (suggestion_id, item_id))
        return {"ok": True}
    result = approve_reminder(db, {**payload, "item_id": item_id})
    db.execute("INSERT INTO suggestion_actions VALUES (?, ?, ?, 'approved')", (suggestion_id, item_id, result["id"]))
    return result


class Handler(BaseHTTPRequestHandler):
    def account_token(self):
        return session_token(self.headers.get("Cookie"))

    @contextmanager
    def request_library(self):
        accounts = self.server.accounts
        user = accounts.user(self.account_token()) if accounts else None
        with ExitStack() as stack:
            if user and not stack.enter_context(accounts.using_library(user["id"])):
                user = None
            self.account = user
            token = LIBRARY_ROOT.set(accounts.library(user["id"]) if user else None)
            try:
                yield not accounts or bool(user)
            finally:
                LIBRARY_ROOT.reset(token)

    def sign_in_page(self):
        return self.send_content(200, (ROOT / "static" / "sign-in.html").read_bytes(), "text/html; charset=utf-8")

    def account_write(self, path):
        if not self.valid_local_write():
            return self.send_json(403, {"error": "Use the SaveSense sign-in page."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError("Invalid sign-in request.")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("Invalid sign-in request.")
            with self.server.auth_slots:
                status, result, headers = self.update_account(path, payload)
            return self.send_json(status, result, headers)
        except (ValueError, UnicodeError) as error:
            return self.send_json(400, {"error": str(error)})
        except (OSError, sqlite3.Error):
            return self.send_json(500, {"error": "SaveSense could not open this account."})

    def update_account(self, path, payload):
        accounts = self.server.accounts
        previous = self.account_token()
        secure = isinstance(self.connection, ssl.SSLSocket)
        denied = (401, {"error": "Sign-in failed. Check your details or try again later."}, {})
        ip = self.client_address[0]
        if path in {"/api/account/password", "/api/account/delete"}:
            user = accounts.user(previous)
            if not user or accounts.login(user["name"], payload.get("current_password"), ip) != user:
                return denied
            if path.endswith("/password"):
                accounts.change_password(user, payload.get("new_password"), payload.get("confirmation"))
            else:
                accounts.delete_account(user["id"], payload.get("confirmation"),
                                        before_remove=self.server.close_uploads)
        elif path != "/api/account/logout":
            name, password = payload.get("username"), payload.get("password")
            user = accounts.register(name, password) if path.endswith("/register") else accounts.login(name, password, ip)
            if not user:
                return denied
            token = LIBRARY_ROOT.set(accounts.library(user["id"]))
            try:
                initialize(samples=False)
            finally:
                LIBRARY_ROOT.reset(token)
            cookie = accounts.start_session(user["id"], previous, secure=secure)
            return 200, {"username": user["name"]}, {"Set-Cookie": cookie}
        cookie = accounts.end_session(previous, secure=secure)
        return 200, {"ok": True}, {"Set-Cookie": cookie}

    def handle_one_request(self):
        self.request_id = uuid4().hex
        self.path = ""
        self.status = self.error_type = None
        started = perf_counter()
        try:
            super().handle_one_request()
        except (OSError, sqlite3.Error, RuntimeError):
            self.close_connection = True
            if not self.status and getattr(self, "command", None):
                self.send_json(500, {"error": "SaveSense could not complete this request."})
        finally:
            error_type = sys.exc_info()[0] or self.error_type
            if self.status or error_type:
                record(self.server.logger, route_name(self.path), self.status or 500,
                       started, error_type, self.request_id)

    def log_request(self, code="-", size="-"):
        self.status = int(code)
        self.error_type = sys.exc_info()[0]

    def log_message(self, format, *args):
        # BaseHTTPRequestHandler includes raw request lines in parser errors.
        self.error_type = sys.exc_info()[0]

    def is_local_host(self, host):
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def send_headers(self, code, length, mime, headers=None):
        self.send_response(code)
        self.send_header("X-Request-ID", self.request_id)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def send_content(self, code, content, mime, headers=None):
        self.send_headers(code, len(content), mime, headers)
        self.wfile.write(content)

    def send_json(self, code, data, headers=None):
        self.send_content(code, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8", headers)

    def do_GET(self):
        if not self.is_local_host(self.headers.get("Host")):
            return self.send_json(HTTPStatus.FORBIDDEN, {"error": "Open SaveSense on localhost."})
        path = urlsplit(self.path).path
        with self.request_library() as allowed:
            if path == "/api/account/session":
                return self.send_json(200, {"beta": bool(self.server.accounts),
                                            "username": self.account["name"] if self.account else None})
            if not allowed and path in {"/", "/sign-in"}:
                return self.sign_in_page()
            if path == "/sign-in":
                return self.send_content(303, b"", "text/plain", {"Location": "/"})
            if not allowed and path not in ASSETS and path != "/api/health":
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            return self.read_request()

    def read_request(self):
        path = urlsplit(self.path)
        if path.path == "/api/backup":
            return self.download_backup()
        previous = re.fullmatch(r"/api/backup/previous/([a-f0-9]{32})", path.path)
        if previous:
            return self.download_backup(previous.group(1))
        if path.path == "/api/health":
            return self.send_json(200, {"app": "SaveSense", "ready": True})
        if path.path == "/api/diagnostics":
            return self.send_json(200, self.server.diagnostics())
        if path.path in ASSETS:
            filename, mime = ASSETS[path.path]
            return self.send_content(200, (ROOT / "static" / filename).read_bytes(), mime)
        with connect() as db:
            if path.path == "/api/import-review":
                return self.send_json(200, review_imports(db))
            if path.path == "/api/tasks":
                rows = db.execute("SELECT id, title, task FROM items WHERE task != 'null' ORDER BY created DESC")
                return self.send_json(200, [{**dict(row), "task": json.loads(row["task"])} for row in rows])
            if path.path == "/api/collections":
                return self.send_json(200, list_collections(db))
            if path.path == "/api/items":
                params = parse_qs(path.query)
                query = params.get("q", [""])[0].strip()[:200]
                collection_id = params.get("collection", [None])[0]
                if collection_id and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone():
                    return self.send_json(404, {"error": "This collection no longer exists."})
                semantic = getattr(self.server, "semantic", None)
                result = list_items(db, query, semantic, collection_id)
                if getattr(self.server, "semantic_loading", False):
                    result["semantic_indexing"] = True
                return self.send_json(200, result)
            match = re.fullmatch(r"/api/items/([a-f0-9]{32})", path.path)
            if match:
                item = find_item(db, match.group(1))
                if item:
                    return self.send_json(200, unpack_item(item))
            match = re.fullmatch(r"/api/items/([a-f0-9]{32})/collections", path.path)
            if match and db.execute("SELECT 1 FROM items WHERE id = ?", match.groups()).fetchone():
                return self.send_json(200, {"collection_ids": item_memberships(db, match.group(1))})
            if path.path == "/api/reminders":
                rows = db.execute(
                    """SELECT reminders.*, items.title AS source FROM reminders
                       JOIN items ON items.id = reminders.item_id ORDER BY due"""
                )
                return self.send_json(200, [dict(row) for row in rows])
            calendar = re.fullmatch(r"/api/reminders/([a-f0-9]{32})/calendar", path.path)
            if calendar:
                reminder = db.execute("""
                    SELECT reminders.*, items.title AS source FROM reminders
                    JOIN items ON items.id = reminders.item_id WHERE reminders.id = ?
                """, calendar.groups()).fetchone()
                if reminder:
                    return self.send_content(200, reminder_calendar(reminder), "text/calendar; charset=utf-8",
                                             {"Content-Disposition": 'attachment; filename="savesense-reminder.ics"'})
            if path.path == "/api/suggestions":
                return self.send_json(200, list_deadlines(db))
            match = re.fullmatch(r"/api/items/([a-f0-9]{32})/file", path.path)
            if match:
                row = db.execute("SELECT file,mime FROM items WHERE id = ?", match.groups()).fetchone()
                if row and row["file"] is not None:
                    return self.send_content(200, row["file"], row["mime"])
            match = re.fullmatch(r"/api/items/([a-f0-9]{32})/page-text", path.path)
            if match:
                row = db.execute("SELECT text, truncated FROM link_contents WHERE item_id = ?", match.groups()).fetchone()
                if row:
                    return self.send_json(200, dict(row))
            match = re.fullmatch(r"/api/items/([a-f0-9]{32})/ocr", path.path)
            if match:
                row = db.execute("""
                    SELECT status, pages, total_pages, error FROM items
                    LEFT JOIN attachment_ocr ON item_id = items.id
                    WHERE items.id = ? AND items.file IS NOT NULL
                """, match.groups()).fetchone()
                if row:
                    return self.send_json(200, {
                        "status": row["status"] or "pending",
                        "pages": json.loads(row["pages"] or "[]"),
                        "total_pages": row["total_pages"] or 0,
                        "error": row["error"] or "",
                    })
        self.send_json(404, {"error": "This page or item could not be found."})

    def do_POST(self):
        path = urlsplit(self.path).path
        if self.server.accounts and path in {"/api/account/register", "/api/account/login", "/api/account/logout",
                                             "/api/account/password", "/api/account/delete"}:
            return self.account_write(path)
        with self.request_library() as allowed:
            if path == CAPTURE_ROUTE:
                return self.extension_post(allowed)
            if not allowed:
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            if path == "/api/backup/preview":
                return self.preview_backup()
            self.mutate()

    def do_DELETE(self):
        with self.request_library() as allowed:
            if not allowed:
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            self.mutate()

    def extension_headers(self):
        origin = self.headers.get("Origin")
        if self.is_local_host(self.headers.get("Host")) and valid_origin(origin):
            return {"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true", "Vary": "Origin"}
        return None

    def do_OPTIONS(self):
        headers = self.extension_headers()
        requested = self.headers.get("Access-Control-Request-Headers", "")
        if (not headers or urlsplit(self.path).path != CAPTURE_ROUTE
                or any(h.strip().lower() not in {"content-type", "x-savesense-capture"}
                       for h in requested.split(",") if h.strip())
                or self.headers.get("Access-Control-Request-Method") != "POST"):
            return self.send_json(403, {"error": "This request is not allowed."})
        self.send_content(204, b"", "application/json", {
            **headers, "Access-Control-Allow-Methods": "POST",
            "Access-Control-Allow-Headers": "Content-Type, X-SaveSense-Capture",
            "Access-Control-Allow-Private-Network": "true",
        })

    def extension_post(self, allowed):
        headers = self.extension_headers()
        if not headers or self.headers.get("X-SaveSense-Capture") != "1":
            return self.send_json(403, {"error": "Open the Save to SaveSense Chrome extension."})
        if not allowed:
            return self.send_json(401, {"error": "Sign in to SaveSense before saving."}, headers)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 450_000:
                return self.send_json(413, {"error": "The save request is too large."}, headers)
            if self.headers.get_content_type() != "application/json":
                return self.send_json(415, {"error": "Expected JSON."}, headers)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Invalid request.")
            with connect() as db:
                result = capture_link(db, payload, create_item)
            self.send_json(201, result, headers)
        except (UnicodeError, json.JSONDecodeError):
            self.send_json(400, {"error": "The request could not be read."}, headers)
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)}, headers)
        except sqlite3.Error:
            self.send_json(500, {"error": "SaveSense could not update its local library."}, headers)

    def valid_local_write(self):
        host = self.headers.get("Host")
        scheme = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
        return self.is_local_host(host) and self.headers.get("Origin") == f"{scheme}://{host}"

    def download_backup(self, previous=None):
        if self.headers.get("Sec-Fetch-Site") not in {None, "same-origin", "none"}:
            return self.send_json(403, {"error": "Download your backup from SaveSense."})
        filename = f"SaveSense-{'before-restore-' if previous else ''}{now()[:10]}.zip"
        try:
            if previous:
                file = (data_root() / "backups" / (previous + ".zip")).open("rb")
                file.seek(0, 2)
            else:
                file = TemporaryFile(dir=data_root())
                try:
                    with connect() as db:
                        db.execute("BEGIN")
                        write_backup(db, file)
                except (OSError, sqlite3.Error):
                    file.close()
                    raise
            with file:
                length = file.tell()
                file.seek(0)
                self.send_headers(200, length, "application/zip", {"Content-Disposition": f'attachment; filename="{filename}"'})
                try:
                    shutil.copyfileobj(file, self.wfile, length=1024 * 1024)
                except (ConnectionError, TimeoutError):
                    pass
        except FileNotFoundError:
            self.send_json(404, {"error": "This backup could not be found."})
        except (OSError, sqlite3.Error):
            self.send_json(500, {"error": "SaveSense could not prepare the backup."})

    def preview_backup(self):
        if not self.valid_local_write():
            return self.send_json(403, {"error": "Open SaveSense on localhost."})
        file = None
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_ARCHIVE:
                return self.send_json(413, {"error": "Choose a SaveSense backup ZIP no larger than 1 GB."})
            if self.headers.get_content_type() != "application/zip":
                return self.send_json(415, {"error": "Choose a SaveSense backup ZIP."})
            file = TemporaryFile(dir=data_root())
            self.connection.settimeout(45)
            remaining = length
            while remaining:
                chunk = self.rfile.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError("The backup upload was incomplete.")
                file.write(chunk)
                remaining -= len(chunk)
            plan = read_backup(file)
            ticket = self.restore_uploads().stage(plan)
            file = None  # The staged restore now owns the file.
            self.send_json(200, {**plan.summary(), "ticket": ticket})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except OSError:
            self.send_json(500, {"error": "SaveSense could not preview the backup."})
        finally:
            if file is not None:
                file.close()

    def mutate(self):
        if not self.valid_local_write():
            return self.send_json(403, {"error": "Open SaveSense on localhost."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 12 * 1024 * 1024:
                return self.send_json(413, {"error": "The request is too large."})
            if self.command == "POST" and self.headers.get_content_type() != "application/json":
                return self.send_json(415, {"error": "Expected JSON."})
            payload = json.loads(self.rfile.read(length)) if length else {}
            if not isinstance(payload, dict):
                raise ValueError("Invalid request.")
            path = urlsplit(self.path).path
            with connect() as db:
                status, result = self.apply_mutation(db, path, payload)
            self.send_json(status, result)
        except (json.JSONDecodeError, UnicodeError):
            self.send_json(400, {"error": "The request could not be read."})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except sqlite3.Error:
            self.send_json(500, {"error": "SaveSense could not update its local library."})
        except OSError:
            self.send_json(500, {"error": "SaveSense could not write the local backup."})

    def restore_uploads(self):
        return self.server.uploads_for(self.account["id"] if self.account else None)

    def apply_mutation(self, db, path, payload):
        if self.command == "POST":
            if path == "/api/backup/discard":
                self.restore_uploads().discard(field(payload, "ticket", 32, True))
                return 200, {"ok": True}
            if path == "/api/backup/restore":
                if payload.get("replace") is not True:
                    raise ValueError("Confirm that you want to replace the library.")
                plan = self.restore_uploads().take(field(payload, "ticket", 32, True))
                with plan.file:
                    return 200, restore_backup(db, data_root(), plan)
            if path == "/api/items":
                collection_id = field(payload, "collection_id", 32)
                if collection_id:
                    db.execute("BEGIN IMMEDIATE")
                if collection_id and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone():
                    raise ValueError("This collection no longer exists. Choose another collection before saving.")
                item = create_item(db, payload, source="share" if payload.get("shared") is True else "manual")
                if collection_id:
                    db.execute("INSERT INTO collection_items VALUES (?, ?)", (collection_id, item["id"]))
                return 201, item
            if path == "/api/collections":
                item_id = field(payload, "item_id", 32)
                if item_id:
                    db.execute("BEGIN IMMEDIATE")
                if item_id and not db.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
                    return 404, {"error": "This saved item could not be found."}
                return 201, create_collection(db, payload.get("name"), item_id)
            if path == "/api/collections/suggest":
                return 200, review_collection(db, payload, getattr(self.server, "semantic", None), allow_preferred=True)
            collection = re.fullmatch(r"/api/collections/([a-f0-9]{32})/rename", path)
            if collection:
                changed = rename_collection(db, collection.group(1), payload.get("name"))
                if changed:
                    return 200, changed
            membership = re.fullmatch(r"/api/items/([a-f0-9]{32})/collections", path)
            if membership:
                changed = update_memberships(db, membership.group(1), payload.get("collection_ids"))
                if changed is not None:
                    return 200, changed
            workflow = re.fullmatch(r"/api/items/([a-f0-9]{32})/(tags|task)", path)
            if workflow:
                item_id, kind = workflow.groups()
                value = clean_tags(payload.get("tags")) if kind == "tags" else clean_task(payload.get("task"))
                query = "UPDATE items SET tags = ? WHERE id = ?" if kind == "tags" else "UPDATE items SET task = ? WHERE id = ?"
                if db.execute(query, (json.dumps(value), item_id)).rowcount:
                    return 200, {kind: value}
                return 404, {"error": "This saved item could not be found."}
            favorite = re.fullmatch(r"/api/items/([a-f0-9]{32})/favorite", path)
            if favorite:
                enabled = payload.get("favorite")
                if type(enabled) is not bool:
                    raise ValueError("Choose whether this item is a favorite.")
                if db.execute("UPDATE items SET favorite = ? WHERE id = ?", (enabled, favorite.group(1))).rowcount:
                    return 200, {"favorite": enabled}
                return 404, {"error": "This saved item could not be found."}
            edit = re.fullmatch(r"/api/items/([a-f0-9]{32})/edit", path)
            if edit:
                updated = edit_item(db, edit.group(1), payload)
                if updated is not None:
                    return 200, updated
            if path == "/api/reminders":
                suggestion_id = field(payload, "suggestion_id", 32)
                if suggestion_id:
                    item_id = field(payload, "item_id", 32, True)
                    return 201, handle_deadline(db, item_id, suggestion_id, payload)
                return 201, approve_reminder(db, payload)
            dismissal = re.fullmatch(r"/api/items/([a-f0-9]{32})/suggestions/([a-f0-9]{32})/dismiss", path)
            if dismissal:
                return 200, handle_deadline(db, *dismissal.groups())
            if path == "/api/chat":
                return 200, ask_library(db, payload, getattr(self.server, "semantic", None),
                                        getattr(self.server, "library_reader", None))
            if path == "/api/chat/compare":
                return 200, compare_collections(db, payload, getattr(self.server, "semantic", None),
                                                getattr(self.server, "library_reader", None))
            retry = re.fullmatch(r"/api/items/([a-f0-9]{32})/ocr", path)
            if retry and db.execute(
                "DELETE FROM attachment_ocr WHERE item_id = ? AND status = 'failed'", retry.groups()
            ).rowcount:
                return 200, {"status": "pending"}
            reminder_action = re.fullmatch(r"/api/reminders/([a-f0-9]{32})/(reopen|snooze)", path)
            if reminder_action:
                reminder_id, action = reminder_action.groups()
                if action == "reopen":
                    changed = db.execute("UPDATE reminders SET completed = NULL WHERE id = ?", (reminder_id,))
                else:
                    expected_due = field(payload, "due", 40, True)
                    previous = datetime.fromisoformat(expected_due)
                    if previous.utcoffset() is None:
                        raise ValueError("Choose a valid reminder.")
                    due = (max(datetime.now(timezone.utc), previous) + timedelta(hours=1)).isoformat(timespec="seconds")
                    changed = db.execute("UPDATE reminders SET due = ? WHERE id = ? AND due = ? AND completed IS NULL",
                                         (due, reminder_id, expected_due))
                    if changed.rowcount:
                        db.execute("DELETE FROM reminder_alerts WHERE reminder_id = ?", (reminder_id,))
                if changed.rowcount:
                    return 200, {"ok": True}
                return 404, {"error": "This reminder is no longer available."}
            complete = re.fullmatch(r"/api/reminders/([a-f0-9]{32})/complete", path)
            if complete and db.execute(
                "UPDATE reminders SET completed = COALESCE(completed, ?) WHERE id = ?", (now(), *complete.groups())
            ).rowcount:
                return 200, {"ok": True}
        elif self.command == "DELETE":
            collection = re.fullmatch(r"/api/collections/([a-f0-9]{32})", path)
            if collection and db.execute("DELETE FROM collections WHERE id = ?", collection.groups()).rowcount:
                return 200, {"ok": True}
            item = re.fullmatch(r"/api/items/([a-f0-9]{32})", path)
            if item and db.execute("DELETE FROM items WHERE id = ?", item.groups()).rowcount:
                return 200, {"ok": True}
        return 404, {"error": "This item or reminder could not be found."}


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, address, handler, accounts=None):
        self.accounts = accounts
        self.workers = {}
        self.models = {"semantic": "not_configured", "reader": "not_configured"}
        self.logger = None
        self.restore_uploads = {}
        # Serialize session issuance with credential changes and revocation.
        self.auth_slots = BoundedSemaphore(1)
        super().__init__(address, handler)
        self.logger = create_logger(DATA / "logs", self.server_port)

    def handle_error(self, request, client_address):
        # handle_one_request already recorded the class. The default socket
        # handler prints the traceback and client address to stderr.
        pass

    def start_worker(self, name, target, *args):
        if name in self.models:
            self.models[name] = "loading"
        thread = BackgroundWorker(self, name, target, args)
        self.workers[name] = thread
        thread.start()

    def diagnostics(self):
        workers = {}
        for name in ("ocr", "reminders", "semantic", "reader"):
            thread = self.workers.get(name)
            if not thread:
                workers[name] = "disabled"
            elif thread.failed:
                workers[name] = "failed"
            elif thread.is_alive():
                workers[name] = "running"
            else:
                workers[name] = "finished" if name == "reader" else "stopped"
        return {
            "versions": {"python": ".".join(map(str, sys.version_info[:3])),
                         "sqlite": sqlite3.sqlite_version, "semantic_index": MODEL_VERSION},
            "models": self.models.copy(), "workers": workers,
        }

    def uploads_for(self, owner):
        return self.restore_uploads.setdefault(owner, RestoreUploads())

    def close_uploads(self, owner):
        # Windows cannot delete a library with an open restore preview.
        uploads = self.restore_uploads.pop(owner, None)
        if uploads:
            uploads.close()

    def server_close(self):
        for uploads in self.restore_uploads.values():
            uploads.close()
        super().server_close()
        if self.logger:
            for handler in self.logger.handlers[:]:
                self.logger.removeHandler(handler)
                handler.close()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class BackgroundWorker(Thread):
    def __init__(self, server, name, target, args):
        super().__init__(name=name, target=target, args=args, daemon=True)
        self.server = server
        self.failed = False

    def run(self):
        started = perf_counter()
        try:
            super().run()
        except (ImportError, OSError, RuntimeError, ValueError, TypeError, KeyError, sqlite3.Error):
            self.fail(started, sys.exc_info()[0])
        finally:
            # Native bindings can also raise their own exception classes.
            if not self.failed and sys.exc_info()[0]:
                self.fail(started, sys.exc_info()[0])

    def fail(self, started, error_type):
        self.failed = True
        if self.name in self.server.models:
            self.server.models[self.name] = "failed"
        if self.name == "semantic":
            self.server.semantic_loading = False
            self.server.semantic = None
        record(self.server.logger, "worker/" + self.name, 500, started, error_type)


def start_server(beta=False):
    accounts = Accounts(DATA / "beta") if beta else None
    if not beta:
        initialize()
    port = 8767 if beta else DEFAULT_PORT
    try:
        server = LocalServer(("127.0.0.1", port), Handler, accounts)
    except OSError as exc:
        if beta or exc.errno not in {48, 98, 10013, 10048}:
            raise
        server = LocalServer(("127.0.0.1", 0), Handler)
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        stop_workers = Event()
        try:
            opener = build_opener(ProxyHandler({}))
            try:
                with opener.open(url + "api/health", timeout=4) as response:
                    ready = json.load(response) == {"app": "SaveSense", "ready": True}
            except (OSError, URLError, ValueError):
                ready = False
            if not ready:
                raise RuntimeError(f"The browser address {url} did not respond to the local connection check.")
            print(f"SaveSense is ready at {url}", flush=True)
            print("Keep this window open while using SaveSense.", flush=True)
            server.start_worker("ocr", run_ocr_worker, stop_workers, accounts)
            if not beta and sys.platform == "win32":
                server.start_worker("reminders", run_reminder_alerts, connect, server.server_port, stop_workers)
            if configured():
                server.semantic_loading = True
                server.start_worker("semantic", run_semantic_worker, server, stop_workers)
            if chat_configured():
                server.start_worker("reader", load_library_reader, server)
            if "--open" in sys.argv:
                webbrowser.open(url)
            worker.join()
        except KeyboardInterrupt:
            pass
        finally:
            stop_workers.set()
            server.shutdown()


def worker_pass(process, accounts):
    if not accounts:
        return process(connect)
    worked = False
    for path in accounts.library_paths():
        with accounts.using_library(path.name) as available:
            if available:
                token = LIBRARY_ROOT.set(path)
                try:
                    worked |= process(connect)
                finally:
                    LIBRARY_ROOT.reset(token)
    return worked


def run_ocr_worker(stop, accounts=None):
    while not stop.is_set():
        try:
            worked = worker_pass(process_next, accounts)
        except sqlite3.Error:
            worked = False
        if not worked:
            stop.wait(1)


def run_semantic_worker(server, stop):
    engine = SemanticSearch()
    server.semantic = engine
    server.semantic_loading = False
    server.models["semantic"] = "ready"
    while not stop.is_set():
        try:
            worked = worker_pass(lambda db: index_next(db, engine), server.accounts)
        except sqlite3.Error:
            worked = False
        if not worked:
            stop.wait(1)


def load_library_reader(server):
    server.library_reader = LibraryReader()
    server.models["reader"] = "ready"


if __name__ == "__main__":
    # Native tokenizers and ONNX can raise extension-specific exceptions.
    # Never print their potentially sensitive messages in a thread traceback.
    def worker_error(args):
        if not isinstance(args.thread, BackgroundWorker):
            threading.__excepthook__(args)

    threading.excepthook = worker_error
    try:
        start_server(beta="--beta" in sys.argv)
    except (OSError, RuntimeError, sqlite3.Error) as error:
        print(f"SaveSense could not start: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
