"""Frozen synthetic v2 benchmark. Never use this split to tune the product."""

import hashlib
import json
import math
import sqlite3
import unicodedata
from pathlib import Path

import chat
import semantic
import server
from evaluation.fixtures import insert, library
from savesense.core.types import Payload

ROOT = Path(__file__).parent
FROZEN = "7fed9302613fc5f06552f4c32f06dadd3336861eb632476370dc5a4b06361f28"


def load_frozen(root: Path = ROOT) -> Payload:
    raw = (root / "heldout_v2.json").read_bytes()
    manifest = (root / "heldout_v2.sha256").read_text().split()
    if hashlib.sha256(raw).hexdigest() != FROZEN or manifest != [FROZEN, "heldout_v2.json"]:
        raise ValueError("Frozen v2 corpus changed. Restore the original test split.")
    return json.loads(raw)


def wilson(hits: int, n: int) -> tuple[float, float] | None:
    """Two-sided 95% Wilson score interval, without continuity correction."""
    if not 0 <= hits <= n:
        raise ValueError("Invalid binomial counts")
    if not n:
        return None
    z = 1.959963984540054
    p = hits / n
    center = hits + z * z / 2
    half = z * math.sqrt(n * p * (1 - p) + z * z / 4)
    return max(0.0, (center - half) / (n + z * z)), min(1.0, (center + half) / (n + z * z))


def estimate(hits: int, n: int) -> str:
    interval = wilson(hits, n)
    if interval is None:
        return "0/0 (undefined)"
    lo, hi = interval
    return f"{hits}/{n} ({100 * lo:.1f}–{100 * hi:.1f}%)"


def normalize(text: str) -> str:
    # Python's \w omits Devanagari vowel signs. Keep all combining marks.
    text = unicodedata.normalize("NFC", text.casefold())
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def contains(text: str, span: str) -> bool:
    return bool(normalize(span)) and f" {normalize(span)} " in f" {normalize(text)} "


def expected_page(case: Payload) -> int | None:
    # fixtures.insert numbers the single screenshot page 1, just like the
    # production engines. Only multipage documents need explicit page labels.
    if isinstance(case["body"], dict) and "image" in case["body"]:
        return 1
    return case.get("page")


def citation(case: Payload, source: Payload, actual: str) -> bool:
    body = case["body"]
    if isinstance(body, list):
        origin, text = "ocr", body[case["page"] - 1]
    elif isinstance(body, dict):
        origin = "web" if "web" in body else "ocr"
        text = body.get("web", body.get("image"))
    else:
        origin, text = "note", body
    return (
        case["id"] == source["id"]
        and case["title"] == source["title"]
        and source["page"] == expected_page(case)
        and source["origin"] == origin
        and contains(text, source["text"])
        and contains(source["text"], case["answer"])
        and contains(source["text"], actual)
    )


def summarize(rows: list[Payload]) -> dict[str, list[int]]:
    ranks = [r["rank"] for row in rows for r in row.get("searches", [])]
    positives = [row for row in rows if "expected" in row]
    negatives = [row for row in rows if "expected" not in row]
    citations = [s for row in rows if row["mode"] == "answer" for s in row["sources"]]
    scores = {
        "top1": [ranks.count(1), len(ranks)],
        "top5": [sum(rank is not None and rank <= 5 for rank in ranks), len(ranks)],
        "exact": [sum(r["exact"] for r in positives), len(positives)],
        "grounded": [sum(r["grounded"] for r in positives), len(positives)],
        "citations": [sum(s["supported"] for s in citations), len(citations)],
        "abstention": [sum(r["abstained"] for r in negatives), len(negatives)],
    }
    return scores


def evaluate(engine: semantic.SemanticSearch, reader: chat.LibraryReader) -> Payload:
    corpus = load_frozen()
    with library() as db:
        rows = measure(db, corpus, engine, reader)
    categories = sorted({r["category"] for r in rows})
    scores = {c: summarize([r for r in rows if r["category"] == c]) for c in categories}
    scores["overall"] = summarize(rows)
    return {"synthetic": True, "sha256": FROZEN, "scores": scores, "rows": rows}


def measure(
    db: sqlite3.Connection, corpus: Payload, engine: semantic.SemanticSearch, reader: chat.LibraryReader
) -> list[Payload]:
    ids = {insert(db, c["title"], c["body"]): c["id"] for c in corpus["items"]}
    db.execute("UPDATE items SET created='2025-01-01T00:00:00+00:00'")
    db.commit()
    for _ in ids:
        if not semantic.index_next(server.connect, engine):
            raise RuntimeError("Incomplete holdout index")
    rows = []
    decoys = {c["decoy"] for c in corpus["items"] if "decoy" in c}
    for index, case in enumerate(corpus["items"] + corpus["unsupported"], 1):
        question = case["question"]
        result = server.ask_library(db, {"question": question}, engine, reader)
        mode, actual = result["mode"], result["answer"]
        row = dict(
            id=case.get("id", f"negative-{index - len(ids)}"),
            category=case["category"],
            question=question,
            actual=actual,
            mode=mode,
            sources=[],
            decoys=sorted(word for word in decoys if mode == "answer" and contains(actual, word)),
        )
        for src in result["sources"]:
            source = dict(src)
            source["id"] = ids[source.pop("item_id")]
            if mode == "answer":
                source["supported"] = "answer" in case and citation(case, source, actual)
            row["sources"].append(source)
        if "answer" in case:
            exact = mode == "answer" and normalize(actual) == normalize(case["answer"])
            row.update(
                expected=case["answer"],
                page=expected_page(case),
                exact=exact,
                grounded=exact and bool(row["sources"]) and all(s["supported"] for s in row["sources"]),
                searches=[],
            )
            for query in case["queries"]:
                ordered = [ids[x["id"]] for x in server.list_items(db, query, engine)["items"]]
                rank = ordered.index(case["id"]) + 1 if case["id"] in ordered else None
                row["searches"].append(dict(query=query, rank=rank, first=ordered[0] if ordered else None))
        else:
            row["abstained"] = mode in {"evidence", "no_answer"}
        rows.append(row)
    return rows
