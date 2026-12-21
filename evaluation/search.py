"""Evaluate production ranking on a separate fixed library of labeled searches."""
import json
from pathlib import Path

import semantic
import server
from evaluation.fixtures import insert, library

ROOT = Path(__file__).parent


def measure(engine):
    cases = json.loads((ROOT / "search.json").read_text(encoding="utf8"))
    if len({c["query"].casefold() for c in cases}) != len(cases):
        raise ValueError("Duplicate query")
    with library() as db:
        ids = [insert(db, c["title"], c["body"]) for c in cases]
        # Ensure tied scores break in fixture order regardless of insertion speed.
        db.execute("UPDATE items SET created='2025-01-01T00:00:00+00:00'")
        db.commit()
        for _ in ids:
            if not semantic.index_next(server.connect, engine):
                raise RuntimeError("Index ended early")
        ranks = {}
        for case, target in zip(cases, ids):
            rows = server.list_items(db, case["query"], engine)["items"]
            ranks[case["query"]] = next((i for i, row in enumerate(rows, 1)
                                         if row["id"] == target), None)
    return cases, ranks


def summarize(cases, ranks):
    if set(ranks) != {case["query"] for case in cases}:
        raise ValueError("Ranking report and queries do not match")
    scores = {}
    for group in ("paraphrase", "mixed", "exact", "overall"):
        subset = [ranks[c["query"]] for c in cases if group == "overall" or c["group"] == group]
        scores[group] = {"queries": len(subset), "top1": subset.count(1),
                         "top5": sum(r is not None and r <= 5 for r in subset),
                         "mrr": round(sum(1 / r for r in subset if r) / len(subset), 4)}
    return scores
