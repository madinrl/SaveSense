"""Save pages on request from the local Chrome extension."""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable

from savesense.core.types import Payload

EXTENSION_ORIGIN = re.compile(r"chrome-extension://[a-p]{32}")
REQUEST_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def valid_origin(origin: str | None) -> bool:
    return bool(EXTENSION_ORIGIN.fullmatch(origin or ""))


def capture_link(db: sqlite3.Connection, payload: Payload, create_item: Callable[..., Payload]) -> Payload:
    db.execute("BEGIN IMMEDIATE")
    request_id = payload.get("request_id")
    if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
        raise ValueError("Invalid save request. Click Save to SaveSense again.")
    previous = db.execute("SELECT item_id FROM capture_saves WHERE request_id = ?", (request_id,)).fetchone()
    if previous:
        item_id = previous["item_id"]
    else:
        item_id = create_item(db, {**payload, "kind": "link"}, title_limit=500, source="chrome")["id"]
        db.execute("INSERT INTO capture_saves VALUES (?, ?)", (request_id, item_id))
    page = db.execute("SELECT truncated FROM link_contents WHERE item_id = ?", (item_id,)).fetchone()
    return {"id": item_id, "page_text_saved": bool(page), "page_text_truncated": bool(page and page["truncated"])}
