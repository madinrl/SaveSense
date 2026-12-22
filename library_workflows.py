from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from savesense.core.types import Payload

SOURCES = {"manual", "chrome", "share", "sample", "import"}


def clean_tags(values: object) -> list[str]:
    if not isinstance(values, list) or len(values) > 20:
        raise ValueError("Use up to 20 tags.")
    tags = {}
    for value in values:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 40:
            raise ValueError("Each tag must contain 1 to 40 characters.")
        tag = value.strip()
        tags.setdefault(tag.casefold(), tag)
    return list(tags.values())


def clean_task(value: object) -> Payload | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"title", "done", "steps"}:
        raise ValueError("Enter a valid task.")
    title, done, steps = value["title"], value["done"], value["steps"]
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 150 or type(done) is not bool:
        raise ValueError("Enter a task title of up to 150 characters.")
    if not isinstance(steps, list) or len(steps) > 30:
        raise ValueError("Use up to 30 checklist steps.")
    for step in steps:
        if (not isinstance(step, dict) or set(step) != {"text", "done"}
                or not isinstance(step["text"], str) or not 1 <= len(step["text"].strip()) <= 240
                or type(step["done"]) is not bool):
            raise ValueError("Each checklist step must contain 1 to 240 characters.")
    return {"title": title.strip(), "done": done,
            "steps": [{"text": step["text"].strip(), "done": step["done"]} for step in steps]}


def unpack_item(item: sqlite3.Row) -> Payload:
    result = dict(item)
    result["tags"] = json.loads(result["tags"])
    result["task"] = json.loads(result["task"])
    return result


def canonical_url(url: str) -> str | None:
    parts = urlsplit(url)
    if not parts.hostname:
        return None
    authority = parts.netloc.lower()
    default_port = ":443" if parts.scheme == "https" else ":80"
    if authority.endswith(default_port):
        authority = authority.removesuffix(default_port)
    return urlunsplit((parts.scheme, authority, parts.path or "/", parts.query, ""))


def review_imports(db: sqlite3.Connection) -> Payload:
    duplicates = defaultdict(list)
    inbox = []
    rows = db.execute("""
        SELECT items.id, title, url, kind, file, capture_issue, ocr.status, ocr.pages,
               ocr.total_pages, link.truncated
        FROM items
        LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
        LEFT JOIN link_contents AS link ON link.item_id = items.id
        WHERE NOT sample ORDER BY created DESC
    """)
    for row in rows:
        entry = {key: row[key] for key in ("id", "title", "kind")}
        issue = None
        if row["file"] is not None:
            digest = hashlib.sha256(row["file"]).hexdigest()
            duplicates[("Identical files", digest)].append(entry)
            if row["status"] == "failed":
                issue = "Text recognition failed. Open the item to retry."
            elif row["status"] != "ready":
                issue = "Waiting for text recognition."
            elif not any(page.get("text", "").strip() for page in json.loads(row["pages"])):
                issue = "Text recognition found no readable text."
            elif row["total_pages"] > 25:
                issue = "Only the first 25 pages were processed."
        elif row["url"]:
            url = canonical_url(row["url"])
            if url:
                duplicates[("Same link", url)].append(entry)
            if row["truncated"]:
                issue = "Only part of the page text was saved."
            elif row["capture_issue"]:
                issue = "The page had no readable text. Only the link was saved."
        if issue:
            inbox.append({**entry, "issue": issue})
    return {"inbox": inbox,
            "duplicates": [{"reason": reason, "items": items} for (reason, _), items in duplicates.items()
                           if len(items) > 1]}


def reminder_calendar(reminder: sqlite3.Row) -> bytes:
    def utc(value):
        return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape(value):
        return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")

    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SaveSense//Reminders//EN",
        "BEGIN:VEVENT", f"UID:{reminder['id']}@savesense.local",
        f"DTSTAMP:{utc(reminder['approved'])}", f"DTSTART:{utc(reminder['due'])}",
        f"SUMMARY:{escape(reminder['title'])}",
        f"DESCRIPTION:{escape('Source: ' + reminder['source'])}", "END:VEVENT", "END:VCALENDAR",
    ]
    folded = []
    for line in lines:
        chunk = bytearray()
        for char in line:
            encoded = char.encode("utf-8")
            if len(chunk) + len(encoded) > 75:
                folded.append(bytes(chunk))
                chunk = bytearray(b" ")
            chunk.extend(encoded)
        folded.append(bytes(chunk))
    return b"\r\n".join(folded) + b"\r\n"
