from __future__ import annotations

import json
import re
import sqlite3

from chat import (
    FOLLOW_UP,
    PAGE_QUERY,
    TOPIC_WORDS,
    LibraryReader,
    answer_question,
    rank_passages,
    source_passages,
)
from savesense.ai.search import find_item, list_items, words
from savesense.core.fields import field
from savesense.core.types import Payload
from semantic import SemanticSearch


def ask_library(
    db: sqlite3.Connection, payload: Payload, semantic: SemanticSearch | None, reader: LibraryReader | None
) -> Payload:
    question = field(payload, "question", 400, True)
    collection_id = field(payload, "collection_id", 32) or None
    scope = field(payload, "item_id", 32)
    previous = field(payload, "previous_item", 32)
    if (
        collection_id
        and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone()
    ):
        raise ValueError("This collection no longer exists. Choose another Ask scope.")
    scoped_item = find_item(db, scope, collection_id) if scope else None
    if scope and scoped_item is None:
        if collection_id:
            raise ValueError("This saved item is unavailable in the selected collection.")
        raise ValueError(
            "This saved item is no longer available. Clear the item filter to search your library."
        )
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
            candidates = [dict(prior)] + [
                candidate for candidate in candidates if candidate["id"] != previous
            ]

    passages = []
    topic = set(words(question)) - TOPIC_WORDS
    for position, item in enumerate(candidates):
        row = db.execute(
            "SELECT pages FROM attachment_ocr WHERE item_id = ? AND status = 'ready'", (item["id"],)
        ).fetchone()
        pages = json.loads(row["pages"]) if row else []
        if item.get("page_text_saved"):
            web = db.execute("SELECT text FROM link_contents WHERE item_id = ?", (item["id"],)).fetchone()
            if web:
                pages.append({"number": None, "text": web["text"]})
        likely_page = (item.get("ocr_match") or item.get("semantic_match") or {}).get("page")
        for page, text, origin in source_passages(item, pages, requested_page):
            priority = 0.30 / (position + 1) + (0.24 if likely_page and page == likely_page else 0)
            passages.append(
                {
                    "item_id": item["id"],
                    "title": item["title"],
                    "kind": item["kind"],
                    "page": page,
                    "text": text,
                    "origin": origin,
                    "priority": priority,
                    "overlap": len(topic.intersection(words(text))),
                }
            )
    # Bound model work while favoring the strongest evidence from each retrieved item.
    passages.sort(key=lambda source: source["overlap"] + source["priority"], reverse=True)
    ranked = rank_passages(question, passages[:48], words, semantic)
    return answer_question(
        question, ranked, reader, bool(page_excerpt), collection_scoped=bool(collection_id)
    )


def compare_collections(
    db: sqlite3.Connection, payload: Payload, semantic: SemanticSearch | None, reader: LibraryReader | None
) -> Payload:
    question = field(payload, "question", 400, True)
    left = field(payload, "left_collection_id", 32)
    right = field(payload, "right_collection_id", 32)
    if not left or not right or left == right:
        raise ValueError("Choose two different collections to compare.")
    collections = {
        row["id"]: dict(row)
        for row in db.execute("SELECT id, name FROM collections WHERE id IN (?, ?)", (left, right))
    }
    if len(collections) != 2:
        raise ValueError("A selected collection no longer exists. Choose another collection.")
    response = {}
    for side, collection_id in (("left", left), ("right", right)):
        result = ask_library(
            db,
            {
                "question": question,
                "collection_id": collection_id,
                "previous_item": field(payload, f"previous_{side}_item", 32),
            },
            semantic,
            reader,
        )
        response[side] = {**result, "collection": collections[collection_id]}
    return response
