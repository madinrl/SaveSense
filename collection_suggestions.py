"""Rank existing collections for an unsaved item without changing its membership."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import TYPE_CHECKING

from savesense.core.types import Payload

if TYPE_CHECKING:
    from semantic import SemanticSearch
import json
import re

from library_collections import list_collections
from semantic import MODEL_VERSION

GENERIC = set("about all and collection demo favorite favourites file folder for from item items link links "
              "my note notes personal saved save saves savesense screenshot test the this to with".split())


def topics(text, words):
    return {token for token in words(text) if len(token) >= 3 and token not in GENERIC}


def suggest_collection(db: sqlite3.Connection, draft: Payload, words: Callable[[str], list[str]], semantic: SemanticSearch | None) -> Payload:
    collections = list_collections(db)
    options = [{"id": entry["id"], "name": entry["name"]} for entry in collections]
    preferred = next((entry for entry in options if entry["id"] == draft["preferred_id"]), None)
    if preferred:
        return {"collections": options, "suggestion": {**preferred, "reason": "You’re saving from this collection."}}
    if not options:
        return {"collections": [], "suggestion": None}

    filename = re.sub(r"\.[a-zA-Z0-9]{1,6}$", "", draft["filename"]).replace("-", " ").replace("_", " ")
    description = " ".join((draft["title"], draft["note"][:600], filename, draft["page_text"][:1400]))
    draft_words = topics(description, words)
    if not draft_words:
        return {"collections": options, "suggestion": None}

    scores = {}
    for entry in options:
        overlap = draft_words & topics(entry["name"], words)
        if any(len(token) >= 4 for token in overlap) or len(overlap) >= 2:
            scores[entry["id"]] = (0.74 + min(0.12, len(overlap) * 0.04), "Matches words in the collection name.")

    # Restrict examples to recent members so large collections do not get more votes by size alone.
    examples = db.execute("""
        WITH recent AS (
            SELECT collection_id, items.title, items.note, sem.vectors, sem.passages,
                   ROW_NUMBER() OVER (PARTITION BY collection_id ORDER BY items.created DESC, items.id) AS position
            FROM collection_items JOIN items ON items.id = collection_items.item_id
            LEFT JOIN semantic_index AS sem ON sem.item_id = items.id AND sem.model_version = ?
        )
        SELECT collection_id, title, note, vectors, passages FROM recent WHERE position <= 6
    """, (MODEL_VERSION,)).fetchall()
    vector = semantic.query_vector(description.strip()[:1800]) if semantic is not None else None

    def record(collection_id, score, reason):
        if score > scores.get(collection_id, (0, ""))[0]:
            scores[collection_id] = (score, reason)

    if vector is not None:
        for start in range(0, len(options), 24):
            batch = options[start:start + 24]
            similarities = semantic.embed([entry["name"] for entry in batch]) @ vector
            for entry, similarity in zip(batch, similarities):
                if similarity >= 0.47:
                    record(entry["id"], float(similarity), "The item’s topic is similar to the collection name.")

    for example in examples:
        overlap = draft_words & topics(example["title"] + " " + example["note"][:700], words)
        if len(overlap) >= 2 and any(len(token) >= 4 for token in overlap):
            record(example["collection_id"], 0.61 + min(0.12, len(overlap) * 0.025),
                   "Shares topics with items already in this collection.")
        if vector is not None and example["vectors"]:
            similarity, _ = semantic.best_match(vector, example["vectors"], json.loads(example["passages"]))
            if similarity >= 0.52:
                record(example["collection_id"], similarity, "Similar to an item already in this collection.")

    ranked = sorted(scores, key=lambda collection_id: scores[collection_id][0], reverse=True)
    suggestion = None
    if ranked and (len(ranked) == 1 or scores[ranked[0]][0] - scores[ranked[1]][0] >= 0.04):
        best = next(entry for entry in options if entry["id"] == ranked[0])
        suggestion = {**best, "reason": scores[ranked[0]][1]}
    return {"collections": options, "suggestion": suggestion}
