"""Run with python -m evaluation.run after setup_chat.py."""
import argparse
import hashlib
import json
import math
import platform
import re
import statistics
import sys
from pathlib import Path
from time import perf_counter

import chat
import semantic
import server
from evaluation.fixtures import insert, library
from evaluation.holdout import estimate, load_frozen
from evaluation.holdout import evaluate as evaluate_holdout
from evaluation.search import measure, summarize

ROOT = Path(__file__).parent


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def evidence(case):
    body = case["body"]
    if isinstance(body, str):
        return "note", body
    if isinstance(body, list):
        return "ocr", body[case["page"] - 1]
    if "image" in body:
        return "ocr", body["image"]
    return "web", body["web"]


def supported(case, item, source, answer):
    origin, passage = evidence(case)
    quote = normalize(source["text"])
    return (source["item_id"] == item and source["title"] == case["title"]
            and source["page"] == case.get("page") and source["origin"] == origin
            and bool(quote) and f" {quote} " in f" {normalize(passage)} "
            and f" {normalize(case['answer'])} " in f" {quote} "
            and bool(normalize(answer)) and f" {normalize(answer)} " in f" {quote} ")


def rank(ids, target):
    return ids.index(target) + 1 if target in ids else None


def elapsed(start):
    return round((perf_counter() - start) * 1000, 3)


def benchmark(fn, inputs):
    fn(inputs[0])
    times = []
    for _ in range(10):
        for value in inputs:
            start = perf_counter()
            fn(value)
            times.append(elapsed(start))
    return dict(samples=len(times), median_ms=round(statistics.median(times), 3),
                p95_ms=sorted(times)[math.ceil(.95 * len(times)) - 1])


def evaluate(db, cases, negatives, engine, reader):
    ids = [insert(db, c["title"], c["body"]) for c in cases]
    start = perf_counter()
    for _ in ids:
        if not semantic.index_next(server.connect, engine):
            raise RuntimeError("Index ended early")
    index_ms = elapsed(start)
    vectors = [(row["item_id"], row["vectors"], json.loads(row["passages"]))
               for row in db.execute("SELECT * FROM semantic_index ORDER BY rowid")]
    assert len(vectors) == len(ids)

    def search(q, model=engine):
        return [r["id"] for r in server.list_items(db, q, model)["items"]]

    def ask(q):
        return server.ask_library(db, {"question": q}, engine, reader)

    searches, answers, citations = [], [], []
    for case, target in zip(cases, ids):
        q = case["query"]
        query = engine.query_vector(q)
        scores = [(item, engine.best_match(query, data, passages)[0]) for item, data, passages in vectors]
        ordered = [item for item, score in sorted(scores, key=lambda pair: -pair[1])
                   if score >= semantic.MIN_SIMILARITY]
        searches.append(dict(query=q, expected=case["title"], keyword=rank(search(q, None), target),
                             semantic=rank(ordered, target), combined=rank(search(q), target)))
        if "question" not in case:
            continue
        result = ask(case["question"])
        correct = result["mode"] == "answer" and normalize(result["answer"]) == normalize(case["answer"])
        checks = []
        for src in result["sources"] if result["mode"] == "answer" else []:
            ok = supported(case, target, src, result["answer"])
            citations.append(ok)
            checks.append(dict(title=src["title"], page=src["page"], quote=src["text"], supported=ok))
        answers.append(dict(question=case["question"], expected=case["answer"], actual=result["answer"],
                            mode=result["mode"], exact=correct, citations=checks))
    refused = []
    for q in negatives:
        result = ask(q)
        refused.append(dict(question=q, mode=result["mode"], actual=result["answer"],
                            abstained=result["mode"] in {"evidence", "no_answer"}))

    def count(flags):
        return [sum(flags), len(flags)]

    scores = {f"{method}@{k}": count([bool(r[method] and r[method] <= k) for r in searches])
              for method in ("keyword", "semantic", "combined") for k in (1, 5)}
    scores["exact"] = count([r["exact"] for r in answers])
    scores["citations"] = count(citations)
    scores["grounded_exact"] = count([bool(r["exact"] and r["citations"] and
                                           all(c["supported"] for c in r["citations"])) for r in answers])
    scores["abstention"] = count([r["abstained"] for r in refused])

    def uncached(q):
        engine.query_vector.cache_clear()
        return search(q)

    queries = [c["query"] for c in cases]
    timing = dict(index_ms=index_ms, keyword=benchmark(lambda q: search(q, None), queries),
                  combined=benchmark(uncached, queries),
                  ask=benchmark(ask, [r["question"] for r in answers]))
    return dict(scores=scores, timing=timing, searches=searches, answers=answers, negatives=refused)


def regressions(scores):
    # Fixed minimum counts for this version of the labeled corpus.
    floors = {"semantic@1": (13, 16), "combined@1": (13, 16), "combined@5": (13, 16),
              "grounded_exact": (8, 10), "abstention": (4, 5)}
    failed = [key for key, (minimum, size) in floors.items()
              if scores[key][1] != size or scores[key][0] < minimum]
    hits, total = scores["citations"]
    if not total or hits != total:
        failed.append("citations")
    return failed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Fail below the regression floors")
    parser.add_argument("--output", type=Path, default=Path("data/evaluation.json"))
    args = parser.parse_args()
    load_frozen()
    if not (semantic.configured() and chat.chat_configured()):
        parser.error("Run python setup_chat.py first. No model metrics were produced.")
    cases, negatives = [json.loads((ROOT / name).read_text(encoding="utf8"))
                        for name in ("cases.json", "negative.json")]
    engine = semantic.SemanticSearch()
    reader = chat.LibraryReader()
    with library() as db:
        report = evaluate(db, cases, negatives, engine, reader)
    queries, ranks = measure(engine)
    report["ranking"] = dict(scores=summarize(queries, ranks), ranks=ranks)
    report["heldout"] = evaluate_holdout(engine, reader)
    report["environment"] = dict(python=platform.python_version(), platform=platform.platform(),
                                 machine=platform.machine(), processor=platform.processor(),
                                 **{name: sys.modules[name].__version__ for name in
                                    ("onnxruntime", "numpy", "tokenizers")})
    report["sha256"] = {label: hashlib.sha256(path.read_bytes()).hexdigest() for label, path in {
        "MiniLM": semantic.MODEL_ROOT / "model.onnx", "TinyRoBERTa": chat.CHAT_ROOT / "model.onnx",
        "cases": ROOT / "cases.json", "negative": ROOT / "negative.json",
        "search": ROOT / "search.json"}.items()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    for metric, (hits, total) in report["scores"].items():
        print(f"{metric}: {estimate(hits, total)}")
    print("Synthetic v2 holdout, counts and 95% Wilson intervals")
    for category, scores in report["heldout"]["scores"].items():
        print(category, " ".join(f"{name}={estimate(*pair)}" for name, pair in scores.items()))
    print(report["timing"])
    print(args.output)
    failures = regressions(report["scores"])
    ranking = report["ranking"]["scores"]
    for group, metrics in ranking.items():
        print("ranking", group, "top1", estimate(metrics["top1"], metrics["queries"]),
              "top5", estimate(metrics["top5"], metrics["queries"]), "MRR", metrics["mrr"])
    for group, size, first, five in [("overall", 104, 80, 89), ("exact", 20, 20, 20)]:
        metrics = ranking[group]
        if metrics["queries"] != size or metrics["top1"] < first or metrics["top5"] < five:
            failures.append("ranking:" + group)
    if args.check and failures:
        parser.exit(1, "Regression checks failed: " + ", ".join(failures) + "\n")


if __name__ == "__main__":
    main()
