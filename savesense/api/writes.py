from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from library_backup import restore_backup
from library_collections import (
    create_collection,
    rename_collection,
    update_memberships,
)
from library_workflows import clean_tags, clean_task
from savesense.ai.questions import ask_library, compare_collections
from savesense.core.clock import now
from savesense.core.fields import field
from savesense.core.imports import import_links
from savesense.core.items import (
    approve_reminder,
    create_item,
    edit_item,
    handle_deadline,
    review_collection,
)
from savesense.core.types import Payload

from . import server as runtime

if TYPE_CHECKING:
    from .server import Handler


def mutate(self: Handler) -> None:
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
        with runtime.connect() as db:
            status, result = apply_mutation(self, db, path, payload)
        self.send_json(status, result)
    except (json.JSONDecodeError, UnicodeError):
        self.send_json(400, {"error": "The request could not be read."})
    except ValueError as exc:
        self.send_json(400, {"error": str(exc)})
    except sqlite3.Error:
        self.send_json(500, {"error": "SaveSense could not update its local library."})
    except OSError:
        self.send_json(500, {"error": "SaveSense could not write the local backup."})


def apply_mutation(self: Handler, db: sqlite3.Connection, path: str, payload: Payload) -> tuple[int, Payload]:
    if self.command == "POST":
        if path in {"/api/import/preview", "/api/import/confirm"}:
            owner = self.account["id"] if self.account else "local"
            return import_links(db, payload, owner, commit=path.endswith("/confirm"))
        if path == "/api/backup/discard":
            self.restore_uploads().discard(field(payload, "ticket", 32, True))
            return 200, {"ok": True}
        if path == "/api/backup/restore":
            if payload.get("replace") is not True:
                raise ValueError("Confirm that you want to replace the library.")
            plan = self.restore_uploads().take(field(payload, "ticket", 32, True))
            with plan.file:
                return 200, restore_backup(db, runtime.data_root(), plan)
        if path == "/api/items":
            collection_id = field(payload, "collection_id", 32)
            if collection_id:
                db.execute("BEGIN IMMEDIATE")
            if (
                collection_id
                and not db.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone()
            ):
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
            return 200, review_collection(
                db, payload, getattr(self.server, "semantic", None), allow_preferred=True
            )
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
            query = (
                "UPDATE items SET tags = ? WHERE id = ?"
                if kind == "tags"
                else "UPDATE items SET task = ? WHERE id = ?"
            )
            if db.execute(query, (json.dumps(value), item_id)).rowcount:
                return 200, {kind: value}
            return 404, {"error": "This saved item could not be found."}
        favorite = re.fullmatch(r"/api/items/([a-f0-9]{32})/favorite", path)
        if favorite:
            enabled = payload.get("favorite")
            if type(enabled) is not bool:
                raise ValueError("Choose whether this item is a favorite.")
            if db.execute(
                "UPDATE items SET favorite = ? WHERE id = ?", (enabled, favorite.group(1))
            ).rowcount:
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
            return 200, handle_deadline(db, dismissal[1], dismissal[2])
        if path == "/api/chat":
            return 200, ask_library(
                db,
                payload,
                getattr(self.server, "semantic", None),
                getattr(self.server, "library_reader", None),
            )
        if path == "/api/chat/compare":
            return 200, compare_collections(
                db,
                payload,
                getattr(self.server, "semantic", None),
                getattr(self.server, "library_reader", None),
            )
        retry = re.fullmatch(r"/api/items/([a-f0-9]{32})/ocr", path)
        if (
            retry
            and db.execute(
                "DELETE FROM attachment_ocr WHERE item_id = ? AND status = 'failed'", retry.groups()
            ).rowcount
        ):
            return 200, {"status": "pending"}
        reminder_action = re.fullmatch(r"/api/reminders/([a-f0-9]{32})/(reopen|snooze)", path)
        if reminder_action:
            reminder_id, action = reminder_action.groups()
            if action == "reopen":
                cursor = db.execute("UPDATE reminders SET completed = NULL WHERE id = ?", (reminder_id,))
            else:
                expected_due = field(payload, "due", 40, True)
                previous = datetime.fromisoformat(expected_due)
                if previous.utcoffset() is None:
                    raise ValueError("Choose a valid reminder.")
                due = (max(datetime.now(timezone.utc), previous) + timedelta(hours=1)).isoformat(
                    timespec="seconds"
                )
                cursor = db.execute(
                    "UPDATE reminders SET due = ? WHERE id = ? AND due = ? AND completed IS NULL",
                    (due, reminder_id, expected_due),
                )
                if cursor.rowcount:
                    db.execute("DELETE FROM reminder_alerts WHERE reminder_id = ?", (reminder_id,))
            if cursor.rowcount:
                return 200, {"ok": True}
            return 404, {"error": "This reminder is no longer available."}
        complete = re.fullmatch(r"/api/reminders/([a-f0-9]{32})/complete", path)
        if (
            complete
            and db.execute(
                "UPDATE reminders SET completed = COALESCE(completed, ?) WHERE id = ?",
                (now(), *complete.groups()),
            ).rowcount
        ):
            return 200, {"ok": True}
    elif self.command == "DELETE":
        collection = re.fullmatch(r"/api/collections/([a-f0-9]{32})", path)
        if collection and db.execute("DELETE FROM collections WHERE id = ?", collection.groups()).rowcount:
            return 200, {"ok": True}
        delete_match = re.fullmatch(r"/api/items/([a-f0-9]{32})", path)
        if delete_match and db.execute("DELETE FROM items WHERE id = ?", delete_match.groups()).rowcount:
            return 200, {"ok": True}
    return 404, {"error": "This item or reminder could not be found."}
