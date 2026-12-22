"""Collection names and many-to-many membership for saved items."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from uuid import uuid4

from savesense.core.types import Payload

ITEM_ID = re.compile(r"[a-f0-9]{32}")


def name_parts(value: object) -> tuple[str, str]:
    if not isinstance(value, str):
        raise ValueError("Enter a collection name.")
    name = " ".join(value.split())
    if not name or len(name) > 80 or any(ord(char) < 32 for char in name):
        raise ValueError("Enter a collection name between 1 and 80 characters.")
    key = unicodedata.normalize("NFKC", name).casefold()
    return name, key


def list_collections(db: sqlite3.Connection) -> list[Payload]:
    rows = db.execute("""
        SELECT collections.id, collections.name, COUNT(collection_items.item_id) AS item_count
        FROM collections LEFT JOIN collection_items ON collection_id = collections.id
        GROUP BY collections.id ORDER BY collections.name_key, collections.id
    """)
    return [dict(row) for row in rows]


def create_collection(db: sqlite3.Connection, name: object, item_id: str | None = None) -> Payload:
    name, key = name_parts(name)
    collection_id = uuid4().hex
    try:
        db.execute("INSERT INTO collections VALUES (?, ?, ?)", (collection_id, name, key))
    except sqlite3.IntegrityError as exc:
        raise ValueError("A collection with that name already exists.") from exc
    if item_id:
        db.execute("INSERT INTO collection_items VALUES (?, ?)", (collection_id, item_id))
    return {"id": collection_id, "name": name}


def rename_collection(db: sqlite3.Connection, collection_id: str, name: object) -> Payload | None:
    name, key = name_parts(name)
    try:
        updated = db.execute(
            "UPDATE collections SET name = ?, name_key = ? WHERE id = ?", (name, key, collection_id)
        ).rowcount
    except sqlite3.IntegrityError as exc:
        raise ValueError("A collection with that name already exists.") from exc
    return {"id": collection_id, "name": name} if updated else None


def item_memberships(db: sqlite3.Connection, item_id: str) -> list[str]:
    return [
        row["collection_id"] for row in db.execute(
            "SELECT collection_id FROM collection_items WHERE item_id = ? ORDER BY collection_id", (item_id,)
        )
    ]


def update_memberships(db: sqlite3.Connection, item_id: str, collection_ids: object) -> Payload | None:
    if not isinstance(collection_ids, list) or len(collection_ids) > 500 or any(
        not isinstance(collection_id, str) or not ITEM_ID.fullmatch(collection_id)
        for collection_id in collection_ids
    ):
        raise ValueError("Choose valid collections.")
    desired = set(collection_ids)
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
        return None
    available = {row["id"] for row in db.execute("SELECT id FROM collections")}
    if not desired.issubset(available):
        raise ValueError("A selected collection no longer exists. Reopen the item and try again.")
    existing = set(item_memberships(db, item_id))
    db.executemany("DELETE FROM collection_items WHERE collection_id = ? AND item_id = ?",
                   [(collection_id, item_id) for collection_id in existing - desired])
    db.executemany("INSERT INTO collection_items VALUES (?, ?)",
                   [(collection_id, item_id) for collection_id in desired - existing])
    return {"collection_ids": sorted(desired)}
