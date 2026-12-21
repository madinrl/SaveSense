from __future__ import annotations

import json
import re
import sqlite3
import unicodedata

from library_workflows import unpack_item
from savesense.core.types import Payload
from semantic import MIN_SIMILARITY, MODEL_VERSION, SemanticSearch

STOP_WORDS = {
    "a",
    "an",
    "i",
    "it",
    "of",
    "to",
    "the",
    "my",
    "that",
    "from",
    "with",
    "saved",
    "find",
    "show",
    "me",
    "about",
    "for",
}
SYNONYMS = [
    {"cafe", "coffee", "cafes", "coffeehouse"},
    {"job", "jobs", "career", "opening", "role", "position", "application"},
    {"recipe", "recipes", "cooking", "ingredients", "meal"},
    {"learn", "learning", "tutorial", "study", "course"},
    {"deadline", "due", "closing"},
]


def words(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in normalized if not unicodedata.combining(c)))


def search_score(
    item: Payload, tokens: list[str], pages: list[Payload], *, hybrid: bool = False
) -> tuple[float, Payload | None]:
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
        key=lambda entry: entry[1],
        default=(None, 0),
    )
    match = None
    if page_score and page is not None:
        evidence = " ".join(page["text"].split())
        hit = next(
            (part for part in re.finditer(r"[^\W_]+", evidence) if sought.intersection(words(part.group()))),
            None,
        )
        start = max(0, hit.start() - 55) if hit else 0
        end = min(len(evidence), start + 190)
        excerpt = ("…" if start else "") + evidence[start:end].strip() + ("…" if end < len(evidence) else "")
        match = {"page": page["number"], "text": excerpt}
    lexical: float = score + 4 * matches
    if hybrid:
        # A single incidental word should not outweigh a coherent passage.
        # Preserve the full keyword bonus for complete matches.
        coverage = matches / len(sought)
        lexical *= coverage**2
    return lexical, match


def list_items(
    db: sqlite3.Connection,
    query: str,
    semantic: SemanticSearch | None = None,
    collection_id: str | None = None,
) -> Payload:
    tokens = [word for word in words(query) if word not in STOP_WORDS] or words(query)
    exact_lookup = len(tokens) <= 3 and any(any(char.isdigit() for char in word) for word in tokens)
    vector = (
        semantic.query_vector(query)
        if semantic is not None and len(tokens) > 1 and not exact_lookup
        else None
    )
    rows = db.execute(
        """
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
    """,
        (
            bool(query),
            bool(query),
            vector is not None,
            vector is not None,
            MODEL_VERSION,
            collection_id,
            collection_id,
        ),
    )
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
            similarity, related = 0.0, None
            if semantic is not None and vector is not None and sem_ready and stored_vectors:
                similarity, related = semantic.best_match(vector, stored_vectors, json.loads(stored_passages))
            if not score and similarity < MIN_SIMILARITY:
                continue
            if match:
                item["page_match" if item["kind"] == "link" else "ocr_match"] = match
            elif (
                related
                and similarity >= MIN_SIMILARITY
                and (not score or related["page"] is not None or related.get("source") == "web")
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


def find_item(db: sqlite3.Connection, item_id: str, collection_id: str | None = None) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        """
        SELECT items.id, kind, title, note, url, filename, mime, created, sample, favorite, tags, task,
               CASE WHEN sample THEN 'sample' ELSE items.source END AS source,
               CASE WHEN items.file IS NOT NULL THEN COALESCE(ocr.status, 'pending') END AS ocr_status,
               link.item_id IS NOT NULL AS page_text_saved
        FROM items LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
        LEFT JOIN link_contents AS link ON link.item_id = items.id
        WHERE items.id = ? AND (? IS NULL OR EXISTS (
            SELECT 1 FROM collection_items WHERE collection_id = ? AND item_id = items.id
        ))
    """,
        (item_id, collection_id, collection_id),
    ).fetchone()
    return row
