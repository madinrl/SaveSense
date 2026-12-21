"""Portable SaveSense archives. Restore accepts data rows, never executable SQL."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from typing import BinaryIO
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as CompressionError

from library_files import KINDS, MAX_FILE, attachment_mime, check_url
from library_workflows import SOURCES, clean_tags, clean_task
from savesense.core.types import Payload

FORMAT = "savesense-library"
VERSION = 3
MAX_ARCHIVE = 1024**3
MAX_EXPANDED = 2 * 1024**3
MAX_MANIFEST = 64 * 1024**2
ROW_ID = re.compile(r"[a-f0-9]{32}")
FIELDS = {
    "items": "id kind title note url filename mime created sample has_file favorite tags task source capture_issue",
    "collections": "id name name_key",
    "collection_items": "collection_id item_id",
    "link_contents": "item_id text truncated",
    "attachment_ocr": "item_id pages total_pages",
    "reminders": "id item_id title due approved completed",
    "suggestion_actions": "id item_id reminder_id action",
    "reminder_alerts": "reminder_id delivered_at",
}


def asset_path(item_id):
    return f"assets/{item_id}"


def write_backup(db: sqlite3.Connection, destination: BinaryIO) -> None:
    tables = {}
    for table, fields in FIELDS.items():
        query = ", ".join(fields.split())
        condition = ""
        if table == "items":
            query = query.replace("has_file", "file IS NOT NULL AS has_file")
        elif table == "attachment_ocr":
            condition = " WHERE status = 'ready'"
        elif table == "reminder_alerts":
            condition = " WHERE delivered_at IS NOT NULL"
        tables[table] = [dict(row) for row in db.execute(f"SELECT {query} FROM {table}{condition} ORDER BY rowid")]
    manifest = {"format": FORMAT, "version": VERSION, "created": datetime.now(timezone.utc).isoformat(),
                "tables": tables}
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        with archive.open("library.json", "w") as output:
            for chunk in json.JSONEncoder(separators=(",", ":")).iterencode(manifest):
                output.write(chunk.encode("utf-8"))
        for row in db.execute("SELECT id, file FROM items WHERE file IS NOT NULL"):
            archive.writestr(asset_path(row["id"]), row["file"])


def known_id(value):
    return isinstance(value, str) and ROW_ID.fullmatch(value) is not None


def timestamp(value):
    return isinstance(value, str) and datetime.fromisoformat(value).utcoffset() is not None


def require(valid, message="This backup contains invalid library data."):
    if not valid:
        raise ValueError(message)


@dataclass
class BackupPlan:
    file: BinaryIO
    tables: dict
    created: str

    def summary(self) -> Payload:
        return {"created": self.created, "items": len(self.tables["items"]),
                "collections": len(self.tables["collections"]), "reminders": len(self.tables["reminders"]),
                "attachments": sum(row["has_file"] for row in self.tables["items"])}


def validate_tables(tables, archive, version):
    require(isinstance(tables, dict) and set(tables) == set(FIELDS))
    for table, fields in FIELDS.items():
        expected = set(fields.split())
        rows = tables[table]
        legacy_items = table == "items" and version < 3
        if legacy_items:
            expected.difference_update({"tags", "task", "source", "capture_issue"})
        if table == "items" and version == 1:
            expected.remove("favorite")
        require(isinstance(rows, list) and all(isinstance(row, dict) and set(row) == expected for row in rows))
        for row in rows:
            if legacy_items:
                row.update(tags="[]", task="null", source="sample" if row["sample"] == 1 else "manual", capture_issue=0)
                if version == 1:
                    row["favorite"] = 0
            for field, value in row.items():
                if field == "id" or field.endswith("_id"):
                    require(known_id(value) or (table == "suggestion_actions" and field == "reminder_id" and value is None))
                elif field in {"sample", "has_file", "truncated", "total_pages", "favorite", "capture_issue"}:
                    require(type(value) is int and value >= 0 and (field == "total_pages" or value in {0, 1}))
                elif field in {"created", "due", "approved", "completed", "delivered_at"}:
                    require((field == "completed" and value is None) or timestamp(value))
                    if value is not None:
                        row[field] = datetime.fromisoformat(value).astimezone(timezone.utc).isoformat(timespec="seconds")
                else:
                    require(isinstance(value, str))
            if table == "items":
                require(row["source"] in SOURCES)
                row["tags"] = json.dumps(clean_tags(json.loads(row["tags"])))
                row["task"] = json.dumps(clean_task(json.loads(row["task"])))

    files = {"library.json"}
    items = {row["id"]: row for row in tables["items"]}
    collections = {row["id"] for row in tables["collections"]}
    reminders = {row["id"]: row["item_id"] for row in tables["reminders"]}
    require(len(items) == len(tables["items"]) and len(collections) == len(tables["collections"])
            and len(reminders) == len(tables["reminders"]))
    require(all(0 < len(row["name"]) <= 80 and row["name_key"] for row in tables["collections"]))
    require(len({row["name_key"] for row in tables["collections"]}) == len(collections))
    require(all(item_id in items for item_id in reminders.values()))
    require(all(0 < len(row["title"]) <= 150 for row in tables["reminders"]))
    for row in items.values():
        require(row["kind"] in KINDS and 0 < len(row["title"]) <= 500 and len(row["note"]) <= 20000)
        require(len(row["filename"]) <= 255 and len(row["url"]) <= 2048)
        if row["kind"] == "link":
            if row["url"] or not row["sample"]:
                check_url(row["url"])
        else:
            require(not row["url"])
        if row["has_file"]:
            require(row["kind"] in {"pdf", "screenshot"} and bool(row["filename"]))
            name = asset_path(row["id"])
            metadata = archive.getinfo(name)
            require(0 < metadata.file_size <= MAX_FILE, "A saved attachment in this backup is too large.")
            with archive.open(metadata) as asset:
                require(bool(row["mime"] and row["mime"] == attachment_mime(row["kind"], asset.read(12))))
            files.add(name)
        else:
            require(not row["mime"] and not row["filename"])
    require(set(archive.namelist()) == files)
    require(all(row["collection_id"] in collections and row["item_id"] in items for row in tables["collection_items"]))
    require(all(row["item_id"] in items and items[row["item_id"]]["kind"] == "link" and len(row["text"]) <= 50000
                for row in tables["link_contents"]))
    for row in tables["attachment_ocr"]:
        require(row["item_id"] in items and items[row["item_id"]]["has_file"])
        pages = json.loads(row["pages"])
        require(isinstance(pages, list) and len(pages) <= 25 and all(
            isinstance(page, dict) and type(page.get("number")) is int and
            1 <= page["number"] <= row["total_pages"] and isinstance(page.get("text"), str) and len(page["text"]) <= 20000
            for page in pages))
    for row in tables["suggestion_actions"]:
        require(row["item_id"] in items and (
            (row["action"] == "approved" and reminders.get(row["reminder_id"]) == row["item_id"]) or
            (row["action"] == "dismissed" and row["reminder_id"] is None)
        ))
    require(all(row["reminder_id"] in reminders for row in tables["reminder_alerts"]))
    for table, keys in {
        "collection_items": ("collection_id", "item_id"), "link_contents": ("item_id",),
        "attachment_ocr": ("item_id",), "suggestion_actions": ("id",), "reminder_alerts": ("reminder_id",),
    }.items():
        require(len({tuple(row[key] for key in keys) for row in tables[table]}) == len(tables[table]))


def read_backup(file: BinaryIO) -> BackupPlan:
    try:
        with ZipFile(file) as archive:
            entries = archive.infolist()
            require(len({entry.filename for entry in entries}) == len(entries))
            require(sum(entry.file_size for entry in entries) <= MAX_EXPANDED, "This backup exceeds the restore size limit.")
            require(all(entry.compress_type in {ZIP_STORED, ZIP_DEFLATED} and not entry.flag_bits & 1 for entry in entries),
                    "Use an unencrypted SaveSense ZIP backup.")
            require(archive.getinfo("library.json").file_size <= MAX_MANIFEST, "This backup index is too large.")
            manifest = json.loads(archive.read("library.json"))
            require(isinstance(manifest, dict) and manifest.get("format") == FORMAT and
                    type(manifest.get("version")) is int and manifest["version"] in (1, 2, VERSION),
                    "Choose a backup exported by this version of SaveSense.")
            require(timestamp(manifest.get("created")))
            tables = manifest.get("tables")
            validate_tables(tables, archive, manifest["version"])
    except (BadZipFile, CompressionError, KeyError, TypeError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("This is not a readable SaveSense backup.") from exc
    return BackupPlan(file, tables, manifest["created"])


def restore_backup(db: sqlite3.Connection, data_root: Path, plan: BackupPlan) -> Payload:
    db.execute("BEGIN IMMEDIATE")
    safety_dir = data_root / "backups"
    safety_dir.mkdir(exist_ok=True)
    safety_id = uuid4().hex
    safety_path = safety_dir / (safety_id + ".zip")
    temporary = None
    try:
        with NamedTemporaryFile(dir=safety_dir, delete=False) as output:
            temporary = Path(output.name)
            write_backup(db, output)
        temporary.replace(safety_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    db.execute("DELETE FROM items")
    db.execute("DELETE FROM collections")
    with ZipFile(plan.file) as archive:
        for row in plan.tables["items"]:
            try:
                file = archive.read(asset_path(row["id"])) if row["has_file"] else None
            except (BadZipFile, CompressionError, RuntimeError) as exc:
                raise ValueError("An attachment in the backup is damaged.") from exc
            db.execute("""
                INSERT INTO items (id,kind,title,note,url,filename,mime,created,sample,file,favorite,tags,task,source,capture_issue)
                VALUES (:id,:kind,:title,:note,:url,:filename,:mime,:created,:sample,:file,:favorite,:tags,:task,:source,:capture_issue)
            """, {**row, "file": file})
    for table in ("collections", "collection_items", "link_contents", "attachment_ocr",
                  "reminders", "suggestion_actions", "reminder_alerts"):
        fields = FIELDS[table].split()
        rows = plan.tables[table]
        if table == "attachment_ocr":
            fields += ["status"]
            rows = [{**row, "status": "ready"} for row in rows]
        elif table == "reminder_alerts":
            fields += ["claim", "retry_at"]
            rows = [{**row, "claim": "", "retry_at": 0} for row in rows]
        db.executemany(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join(':'+key for key in fields)})", rows)
    return {**plan.summary(), "previous_backup": safety_id}


class RestoreUploads:
    def __init__(self) -> None:
        self.lock = Lock()
        self.pending = None

    def stage(self, plan: BackupPlan) -> str:
        with self.lock:
            self._close_pending()
            ticket = uuid4().hex
            self.pending = (ticket, monotonic() + 900, plan)
            return ticket

    def take(self, ticket: str) -> BackupPlan:
        with self.lock:
            if self.pending and self.pending[1] < monotonic():
                self._close_pending()
            if not self.pending or self.pending[0] != ticket:
                raise ValueError("The restore preview expired. Preview the backup again.")
            plan = self.pending[2]
            self.pending = None
            return plan

    def discard(self, ticket: str) -> None:
        with self.lock:
            if self.pending and self.pending[0] == ticket:
                self._close_pending()

    def close(self) -> None:
        with self.lock:
            self._close_pending()

    def _close_pending(self):
        if self.pending:
            self.pending[2].file.close()
            self.pending = None
