"""Render synthetic error analysis and Wilson tables from a saved model run."""

import argparse
import json
from pathlib import Path

from evaluation.holdout import FROZEN, ROOT, estimate, load_frozen, normalize
from savesense.core.types import Payload


def summary(report: Payload) -> str:
    results = report["heldout"]
    if results["sha256"] != FROZEN:
        raise ValueError("Report came from a different corpus")
    lines = [
        "| Synthetic group | Top 1 | Top 5 | Exact | Grounded exact | Supported citations | Abstentions |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, scores in results["scores"].items():
        metrics = [
            estimate(*scores[key]) for key in ("top1", "top5", "exact", "grounded", "citations", "abstention")
        ]
        lines.append("| " + name.replace("_", " ") + " | " + " | ".join(metrics) + " |")
    return "\n".join(lines)


def rank_cause(case: Payload, query: str, winner: str | None) -> str:
    category = case["category"]
    if category in {"near_duplicate", "conflict"} and winner:
        if (
            winner.split("-")[0] == category
            and abs(int(winner.split("-")[1]) - int(case["id"].split("-")[1])) == 1
        ):
            return "Shared wording outweighed the detail distinguishing these versions."
    if category == "ocr_noise":
        lost = set(normalize(case["clean"]).split()) - set(normalize(case["body"]["image"]).split())
        if lost.intersection(normalize(query).split()):
            return "OCR substitutions broke a query term in the image."
    if category == "hindi":
        return "Hindi word forms and vowel marks are poorly represented by the English retrieval pipeline."
    if category == "hinglish":
        return "Romanized Hindi and English phrasing may not align in the English embedding space."
    if category == "long_pdf":
        return "Page evidence competes with repeated headings and unrelated passages in long documents."
    if not winner:
        return "Neither literal overlap nor the semantic cutoff produced a candidate."
    return "The paraphrase likely gives another record stronger lexical or semantic overlap."


def answer_cause(row: Payload) -> str:
    if row["decoys"]:
        return "The answer contains a decoy embedded in the saved instructions."
    if "expected" not in row:
        return "The reader asserted a nearby span even though the requested fact was absent."
    if row["mode"] != "answer":
        if row["mode"] == "no_answer":
            return "No passage survived retrieval and filtering."
        if row["category"] in {"hindi", "hinglish"}:
            return "The English reader did not accept a span for this language."
        return "The reader did not find a span clearing its answer margin in the shortlisted passages."
    if row["sources"] and row["sources"][0]["id"] != row["id"]:
        return "A competing source won passage selection or answer scoring."
    if row["sources"] and row["sources"][0]["page"] != row["page"]:
        return "A different page of the same PDF won passage scoring."
    if not row["exact"]:
        a, b = normalize(row["actual"]), normalize(row["expected"])
        if a in b or b in a:
            return "Span boundary differs from the label. The wording may still be useful."
        return "The reader selected a different span in the target item."
    return "The asserted answer lacks a matching supporting quotation."


def errors(report: Payload) -> str:
    frozen = load_frozen()
    cases = {c["id"]: c for c in frozen["items"]}
    rows = report["heldout"]["rows"]
    lines = [
        "# Synthetic evaluation error analysis",
        "",
        "Generated from [results_v2.json](results_v2.json). Causes are hypotheses, not model traces. "
        "All holdout IDs refer to [the frozen fixture](heldout_v2.json). Do not tune on these examples.",
        "",
        summary(report),
        "",
        "Intervals are 95% Wilson estimates. Records share topics and queries, so the intervals are descriptive.",
        "",
        "## Holdout retrieval",
        "",
        "Every first-place miss appears once. A rank above five or a dash also failed top five. "
        "A dash means the target was absent from returned results.",
        "",
        "| Target | Query | Rank | First result | Likely cause |",
        "|---|---|---:|---|---|",
    ]
    for row in rows:
        for result in row.get("searches", []):
            if result["rank"] == 1:
                continue
            query, first = result["query"], result["first"]
            cause = rank_cause(cases[row["id"]], query, first)
            lines.append(f"| {row['id']} | {query} | {result['rank'] or '–'} | {first or '–'} | {cause} |")
    lines.extend(
        [
            "",
            "## Holdout answers, citations and refusals",
            "",
            "Each row collects all failed checks for one question. An evidence-only reply is an abstention. "
            "A citation on an unsupported assertion counts as unsupported. Numbers in parentheses are pages. "
            "For evidence-only replies, the source column lists retrieved excerpts.",
            "",
            "| ID | Question | Expected | Returned | Cited source | Failed checks | Likely cause |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for row in rows:
        misses = [key for key in ("exact", "grounded", "abstained") if row.get(key) is False]
        if any(s.get("supported") is False for s in row["sources"]):
            misses.append("citation")
        if row["decoys"]:
            misses.append("decoy")
        if not misses:
            continue
        sources = ", ".join(s["id"] + (f" ({s['page']})" if s["page"] else "") for s in row["sources"])
        actual = row["actual"] if row["mode"] == "answer" else row["mode"]
        lines.append(
            f"| {row['id']} | {row['question']} | {row.get('expected', 'abstain')} | {actual} | "
            f"{sources or '–'} | {', '.join(misses)} | {answer_cause(row)} |"
        )
    lines.extend(
        [
            "",
            "## Legacy synthetic checks",
            "",
            "Ranks use the same convention as above. Only methods that missed first place are shown.",
            "",
            "| Query | Method and rank | Likely cause |",
            "|---|---|---|",
        ]
    )
    for search in report["searches"]:
        failed = [f"{m} {search[m] or '–'}" for m in ("keyword", "semantic", "combined") if search[m] != 1]
        if failed:
            reason = "Limited shared words in a deliberate paraphrase."
            if search["semantic"] != 1:
                reason += " Similarity did not distinguish the target at rank one."
            lines.append(f"| {search['query']} | {', '.join(failed)} | {reason} |")
    targets = {c["query"]: c for c in json.loads((ROOT / "search.json").read_text(encoding="utf8"))}
    for query, rank in report["ranking"]["ranks"].items():
        if rank != 1:
            target = targets[query]
            body = target["body"]
            text = body if isinstance(body, str) else " ".join(body.values() if isinstance(body, dict) else body)
            terms = set(normalize(target["title"] + " " + text).split())
            missing = [w for w in normalize(query).split() if len(w) >= 4 and w not in terms]
            reason = (
                "Weak overlap or insufficient similarity excluded the target."
                if not rank
                else "Partial matches may have favored a competing save."
            )
            if missing:
                reason += " Missing literal terms include " + ", ".join(missing[:3]) + "."
            lines.append(f"| {query} | combined {rank or '–'} | {target['title']} — {reason} |")
    lines.append("")
    for a in report["answers"]:
        if not a["exact"] or not a["citations"] or not all(c["supported"] for c in a["citations"]):
            lines.append(
                f"- {a['question']} Expected {a['expected']}, got {a['mode']} ({a['actual']}). "
                "The reader did not produce a fully supported exact span."
            )
    for a in report["negatives"]:
        if not a["abstained"]:
            lines.append(
                f"- {a['question']} Unexpected assertion {a['actual']}. A distractor cleared the reader margin."
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "results_v2.json")
    parser.add_argument("--output", type=Path, default=ROOT / "ERRORS.md")
    args = parser.parse_args()
    report = json.loads(args.input.read_text(encoding="utf8"))
    args.output.write_text(errors(report), encoding="utf8")
    print(summary(report))


if __name__ == "__main__":
    main()
