from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from library_collections import (
    item_memberships,
    list_collections,
)
from library_workflows import reminder_calendar, review_imports, unpack_item
from savesense.ai.search import find_item
from savesense.core.items import (
    list_deadlines,
)

from . import backups
from . import server as runtime

if TYPE_CHECKING:
    from .server import Handler


def read_request(self: Handler) -> None:
    path = urlsplit(self.path)
    if path.path == "/api/backup":
        return backups.download_backup(self)
    previous = re.fullmatch(r"/api/backup/previous/([a-f0-9]{32})", path.path)
    if previous:
        return backups.download_backup(self, previous.group(1))
    if path.path == "/api/health":
        return self.send_json(200, {"app": "SaveSense", "ready": True})
    if path.path == "/api/diagnostics":
        return self.send_json(200, self.server.diagnostics())
    if path.path in runtime.ASSETS:
        filename, mime = runtime.ASSETS[path.path]
        return self.send_content(200, (runtime.ROOT / "static" / filename).read_bytes(), mime)
    with runtime.connect() as db:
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
            if (
                collection_id
                and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone()
            ):
                return self.send_json(404, {"error": "This collection no longer exists."})
            semantic = getattr(self.server, "semantic", None)
            result = runtime.list_items(db, query, semantic, collection_id)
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
            reminder = db.execute(
                """
                SELECT reminders.*, items.title AS source FROM reminders
                JOIN items ON items.id = reminders.item_id WHERE reminders.id = ?
            """,
                calendar.groups(),
            ).fetchone()
            if reminder:
                return self.send_content(
                    200,
                    reminder_calendar(reminder),
                    "text/calendar; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="savesense-reminder.ics"'},
                )
        if path.path == "/api/suggestions":
            return self.send_json(200, list_deadlines(db))
        match = re.fullmatch(r"/api/items/([a-f0-9]{32})/file", path.path)
        if match:
            row = db.execute("SELECT file,mime FROM items WHERE id = ?", match.groups()).fetchone()
            if row and row["file"] is not None:
                return self.send_content(200, row["file"], row["mime"])
        match = re.fullmatch(r"/api/items/([a-f0-9]{32})/page-text", path.path)
        if match:
            row = db.execute(
                "SELECT text, truncated FROM link_contents WHERE item_id = ?", match.groups()
            ).fetchone()
            if row:
                return self.send_json(200, dict(row))
        match = re.fullmatch(r"/api/items/([a-f0-9]{32})/ocr", path.path)
        if match:
            row = db.execute(
                """
                SELECT status, pages, total_pages, error FROM items
                LEFT JOIN attachment_ocr ON item_id = items.id
                WHERE items.id = ? AND items.file IS NOT NULL
            """,
                match.groups(),
            ).fetchone()
            if row:
                return self.send_json(
                    200,
                    {
                        "status": row["status"] or "pending",
                        "pages": json.loads(row["pages"] or "[]"),
                        "total_pages": row["total_pages"] or 0,
                        "error": row["error"] or "",
                    },
                )
    self.send_json(404, {"error": "This page or item could not be found."})
