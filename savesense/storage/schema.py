from __future__ import annotations

import sqlite3
from uuid import uuid4

from savesense.core.clock import now


def initialize_schema(db: sqlite3.Connection, samples: bool) -> None:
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
        db.execute(
            "ALTER TABLE items ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1))"
        )
    if "tags" not in columns:
        db.execute("ALTER TABLE items ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")
        db.execute("ALTER TABLE items ADD COLUMN task TEXT NOT NULL DEFAULT 'null'")
        db.execute("ALTER TABLE items ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'")
        db.execute("UPDATE items SET source = 'chrome' WHERE id IN (SELECT item_id FROM capture_saves)")
        db.execute("UPDATE items SET source = 'sample' WHERE sample")
    if "capture_issue" not in columns:
        db.execute(
            "ALTER TABLE items ADD COLUMN capture_issue INTEGER NOT NULL DEFAULT 0 CHECK (capture_issue IN (0, 1))"
        )
    seeded = db.execute("INSERT OR IGNORE INTO settings VALUES ('seeded')").rowcount
    if seeded and samples:
        examples = [
            (
                "link",
                "Where to find good coffee",
                "A shortlist of rooftop cafés and coffee spots to visit this weekend.",
                "",
            ),
            (
                "note",
                "Ideas for my reading list",
                "Books to come back to when I want something thoughtful to read.",
                "",
            ),
            (
                "pdf",
                "Design research playbook",
                "Interview prompts and a checklist for the next research session.",
                "",
            ),
            (
                "screenshot",
                "Product designer opening",
                "A role to look into. Check the application deadline before applying.",
                "",
            ),
            (
                "note",
                "Weeknight dinner ideas",
                "Three quick recipes to try. Start with the lemon pasta and make a grocery list.",
                "",
            ),
            (
                "link",
                "A guide to better typography",
                "A reference for type scales, spacing, and building a clear visual hierarchy.",
                "",
            ),
        ]
        db.executemany(
            """INSERT INTO items (id,kind,title,note,url,filename,mime,created,sample)
               VALUES (?,?,?,?,?,'','',?,1)""",
            [(uuid4().hex, *row, now()) for row in examples],
        )
