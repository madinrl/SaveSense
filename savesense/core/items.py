from __future__ import annotations

import base64
import binascii
import json
import re
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from collection_suggestions import suggest_collection
from deadlines import suggestions as detect_deadlines
from library_files import KINDS, MAX_FILE, attachment_mime, check_url
from library_workflows import unpack_item
from savesense.ai.search import find_item, words
from savesense.core.clock import now
from savesense.core.fields import field
from savesense.core.types import Payload
from semantic import SemanticSearch


def review_collection(
    db: sqlite3.Connection, payload: Payload, semantic: SemanticSearch | None, allow_preferred: bool = False
) -> Payload:
    draft = {
        "title": field(payload, "title", 500, True),
        "note": field(payload, "note", 20000),
        "filename": field(payload, "filename", 255),
        "page_text": field(payload, "page_text", 50_000),
        "preferred_id": field(payload, "preferred_id", 32) if allow_preferred else "",
    }
    return suggest_collection(db, draft, words, semantic)


def create_item(
    db: sqlite3.Connection, payload: Payload, title_limit: int = 150, source: str = "manual"
) -> Payload:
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
        db.execute(
            "INSERT INTO link_contents VALUES (?, ?, ?)",
            (
                item_id,
                page_text,
                int(payload.get("page_text_truncated") is True),
            ),
        )
    elif source == "chrome" and payload.get("page_text_requested") is True:
        db.execute("UPDATE items SET capture_issue = 1 WHERE id = ?", (item_id,))
    return {"id": item_id}


def parse_attachment(kind: str, payload: Payload) -> tuple[str, str, bytes]:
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


def edit_item(db: sqlite3.Connection, item_id: str, payload: Payload) -> Payload | None:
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
        db.execute(
            "UPDATE items SET filename = ?, mime = ?, file = ? WHERE id = ?",
            (filename, mime, attachment, item_id),
        )
        db.execute("DELETE FROM attachment_ocr WHERE item_id = ?", (item_id,))
    db.execute("UPDATE items SET title = ?, note = ?, url = ? WHERE id = ?", (title, note, url, item_id))
    db.execute("DELETE FROM semantic_index WHERE item_id = ?", (item_id,))
    updated = find_item(db, item_id)
    return unpack_item(updated) if updated else None


def approve_reminder(db: sqlite3.Connection, payload: Payload) -> Payload:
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


def list_deadlines(db: sqlite3.Connection, item_id: str | None = None) -> list[Payload]:
    selection = "WHERE items.id = ?" if item_id else ""
    rows = db.execute(
        f"""
        SELECT items.id, kind, title, note, ocr.pages FROM items
        LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id AND ocr.status = 'ready'
        {selection} ORDER BY items.created DESC, items.rowid ASC
    """,
        (item_id,) if item_id else (),
    )
    acted = {row["id"] for row in db.execute("SELECT id FROM suggestion_actions")}
    return [
        suggestion
        for item in rows
        for suggestion in detect_deadlines(item, json.loads(item["pages"] or "[]"))
        if suggestion["id"] not in acted
    ]


def handle_deadline(
    db: sqlite3.Connection, item_id: str, suggestion_id: str, payload: Payload | None = None
) -> Payload:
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
        db.execute(
            "INSERT INTO suggestion_actions VALUES (?, ?, NULL, 'dismissed')", (suggestion_id, item_id)
        )
        return {"ok": True}
    result = approve_reminder(db, {**payload, "item_id": item_id})
    db.execute(
        "INSERT INTO suggestion_actions VALUES (?, ?, ?, 'approved')", (suggestion_id, item_id, result["id"])
    )
    return result
