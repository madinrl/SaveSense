"""Parse exported bookmarks as inert text and recompute the plan before committing."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

from library_collections import create_collection, name_parts
from library_files import check_url
from library_workflows import canonical_url, clean_tags
from savesense.core.items import create_item
from savesense.core.types import Payload

MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 10_000


@dataclass
class Bookmark:
    title: str
    url: str
    tags: str = ""
    note: str = ""
    folder: str = ""
    error: str = ""


class BookmarksHTML(HTMLParser):
    """Netscape bookmark exports use H3 followed by a nested DL per folder."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Bookmark] = []
        self.folders: list[str] = []
        self.pending = ""
        self.in_heading = False
        self.anchor: Bookmark | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"dt", "h3", "dl", "a"}:
            self.anchor = None
        if tag == "h3":
            self.in_heading = True
            self.pending = ""
        elif tag == "dl":
            self.folders.append(self.pending.strip())
            self.pending = ""
        elif tag == "a":
            if len(self.rows) >= MAX_ROWS:
                raise ValueError("Split the export into files of at most 10,000 bookmarks.")
            values = dict(attrs)
            self.anchor = Bookmark(
                "",
                values.get("href") or "",
                values.get("tags") or "",
                folder=self.folders[-1] if self.folders else "",
            )
            self.rows.append(self.anchor)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h3":
            self.in_heading = False
        if tag in {"a", "dl"}:
            self.anchor = None
        if tag == "dl" and self.folders:
            self.folders.pop()

    def handle_data(self, data: str) -> None:
        if self.in_heading:
            self.pending += data
        elif self.anchor is not None:
            self.anchor.title += data


def parse_export(kind: str, text: str) -> list[Bookmark]:
    if not text.strip() or len(text.encode("utf8")) > MAX_BYTES or "\x00" in text:
        raise ValueError("Choose a nonempty UTF-8 export up to 4 MiB.")
    text = text.lstrip("\ufeff")
    if kind == "bookmarks":
        parser = BookmarksHTML()
        try:
            parser.feed(text)
            parser.close()
        except AssertionError as exc:
            raise ValueError("Could not parse the bookmarks HTML.") from exc
        return parser.rows
    if kind not in {"pocket", "raindrop"}:
        raise ValueError("Choose browser bookmarks, Pocket or Raindrop.")
    rows: list[Bookmark] = []
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = [h.strip().casefold() for h in next(reader, [])]
        if "url" not in headers or len(set(headers)) != len(headers):
            raise ValueError("CSV must have distinct column names and a URL column.")
        for fields in reader:
            if not fields:
                continue
            if len(rows) >= MAX_ROWS:
                raise ValueError("Split the export into files of at most 10,000 bookmarks.")
            if len(fields) != len(headers):
                rows.append(Bookmark("", "", error="Wrong number of CSV fields"))
                continue
            row = dict(zip(headers, fields))
            note = row.get("note", "").strip()
            if kind == "raindrop":
                excerpt = row.get("excerpt", "").strip()
                if excerpt and note != excerpt:
                    note = "\n\n".join(filter(None, (note, excerpt)))
            rows.append(
                Bookmark(
                    row.get("title", ""),
                    row["url"],
                    row.get("tags", ""),
                    note,
                    row.get("folder", "") if kind == "raindrop" else "",
                )
            )
    except csv.Error as exc:
        raise ValueError(
            f"Malformed CSV near line {reader.line_num}. Check quoting and field lengths."
        ) from exc
    return rows


def plan(db: sqlite3.Connection, rows: list[Bookmark]) -> list[Payload]:
    if not rows:
        raise ValueError("No bookmarks found. Check the export format.")
    existing = {
        canonical_url(row[0]) for row in db.execute("SELECT url FROM items WHERE kind='link' AND NOT sample")
    }
    seen: set[str] = set()
    entries: list[Payload] = []
    for number, row in enumerate(rows, 1):
        url = row.url.strip()
        title = row.title.strip() or url[:500]
        entry: Payload = {"number": number, "title": title[:500], "status": "invalid"}
        entries.append(entry)
        if row.error:
            entry["reason"] = row.error
            continue
        try:
            parsed = urlsplit(check_url(url))
            if (
                len(url) > 2048
                or parsed.username is not None
                or "\\" in url
                or any(ord(c) < 32 for c in url)
                or parsed.port == 0
            ):
                raise ValueError
        except ValueError:
            entry.update(title=row.title.strip()[:500], reason="Invalid or unsupported HTTP(S) address")
            continue
        entry["url"] = url
        key = canonical_url(url)
        assert key is not None  # check_url already required a hostname.
        if key in existing or key in seen:
            entry.update(
                status="duplicate", reason="Already saved" if key in existing else "Repeated in file"
            )
            continue
        try:
            if len(title) > 500 or len(row.note) > 20_000:
                raise ValueError("Title exceeds 500 characters or note exceeds 20,000 characters")
            folder = name_parts(row.folder)[0] if row.folder.strip() else ""
            tags = clean_tags([tag.strip() for tag in re.split(r"[,|]", row.tags) if tag.strip()])
        except ValueError as exc:
            entry["reason"] = str(exc)
            continue
        seen.add(key)
        entry.update(status="new", folder=folder, tags=tags, note=row.note)
    return entries


def import_links(db: sqlite3.Connection, payload: Payload, owner: str, commit: bool) -> tuple[int, Payload]:
    kind, text = payload.get("format"), payload.get("text")
    if not isinstance(kind, str) or not isinstance(text, str):
        raise ValueError("Choose a bookmark export file.")
    rows = parse_export(kind, text)
    if commit:
        db.execute("BEGIN IMMEDIATE")
    entries = plan(db, rows)
    ready = [e for e in entries if e["status"] == "new"]
    counts = {
        status: sum(e["status"] == status for e in entries) for status in ("new", "duplicate", "invalid")
    }
    # Stateless preview. The client sends the export again, never a trusted set of rows.
    signature = hashlib.sha256(json.dumps([owner, kind, entries], sort_keys=True).encode()).hexdigest()
    if not commit:
        return 200, {"counts": counts, "entries": entries, "preview": signature}
    if payload.get("confirm") is not True or payload.get("preview") != signature:
        return 409, {"error": "The preview no longer matches. Preview the export again."}
    folders = {r[0]: r[1] for r in db.execute("SELECT name_key, id FROM collections")}
    created = 0
    for entry in ready:
        saved = create_item(db, {**entry, "kind": "link"}, title_limit=500, source="import")
        item_id = saved["id"]
        if entry["tags"]:
            db.execute("UPDATE items SET tags=? WHERE id=?", (json.dumps(entry["tags"]), item_id))
        if entry["folder"]:
            name, key = name_parts(entry["folder"])
            if key not in folders:
                folders[key] = create_collection(db, name)["id"]
                created += 1
            db.execute("INSERT INTO collection_items VALUES (?, ?)", (folders[key], item_id))
    return 200, {"counts": counts, "imported": len(ready), "collections_created": created}
