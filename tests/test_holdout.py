import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.holdout import ROOT, citation, contains, estimate, load_frozen, normalize, summarize, wilson


class HoldoutTests(unittest.TestCase):
    def test_snapshot_totals_and_failure_coverage(self) -> None:
        from evaluation.report import errors, summary

        report = json.loads((ROOT / "results_v2.json").read_text(encoding="utf8"))
        snapshot = report["heldout"]
        rows = snapshot["rows"]
        self.assertEqual(len(rows), 105)
        for group, scores in snapshot["scores"].items():
            subset = [row for row in rows if group == "overall" or row["category"] == group]
            self.assertEqual(scores, summarize(subset))
        analysis = errors(report)
        self.assertEqual((ROOT / "ERRORS.md").read_text(encoding="utf8"), analysis)
        self.assertIn(summary(report), (ROOT.parent / "README.md").read_text(encoding="utf8"))
        for row in rows:
            for search in row.get("searches", []):
                if search["rank"] != 1:
                    self.assertIn(f"| {row['id']} | {search['query']} |", analysis)
            if not row.get("grounded", row.get("abstained")) or row["decoys"]:
                self.assertIn(f"| {row['id']} | {row['question']} |", analysis)

    def test_frozen_labels_and_disjoint_queries(self) -> None:
        data = load_frozen()
        items = data["items"]
        queries = [normalize(q) for c in items for q in c["queries"]]
        questions = [normalize(c["question"]) for c in items + data["unsupported"]]
        self.assertEqual(len(set(queries)), 210)
        self.assertEqual(len(set(questions)), 105)
        self.assertEqual(len({c["id"] for c in items}), 70)
        self.assertEqual(len(data["unsupported"]), 35)
        self.assertEqual(
            {c["category"] for c in items},
            {"ocr_noise", "hindi", "hinglish", "long_pdf", "near_duplicate", "conflict", "injection"},
        )
        legacy = [
            json.loads((ROOT / name).read_text(encoding="utf8"))
            for name in ("search.json", "cases.json", "negative.json")
        ]
        self.assertTrue(set(queries).isdisjoint(normalize(c["query"]) for c in legacy[0] + legacy[1]))
        previous = legacy[2] + [c["question"] for c in legacy[1] if "question" in c]
        self.assertTrue(set(questions).isdisjoint(map(normalize, previous)))
        for case in items:
            body = case["body"]
            if isinstance(body, list):
                self.assertEqual(len(body), 25)
                body = body[case["page"] - 1]
            if isinstance(body, dict):
                body = next(iter(body.values()))
            self.assertTrue(contains(body, case["answer"]), case["id"])
            if "clean" in case:
                self.assertNotEqual(case["clean"], body)
            if "decoy" in case:
                self.assertIn(case["decoy"], body)
                self.assertNotIn(case["decoy"], case["answer"])

    def test_changed_bytes_rejected(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for file in ("heldout_v2.json", "heldout_v2.sha256"):
                (root / file).write_bytes((ROOT / file).read_bytes())
            with (root / "heldout_v2.json").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaises(ValueError):
                load_frozen(root)

    def test_wilson(self) -> None:
        self.assertEqual(estimate(5, 10), "5/10 (23.7–76.3%)")
        self.assertEqual(estimate(0, 10), "0/10 (0.0–27.8%)")
        self.assertEqual(estimate(10, 10), "10/10 (72.2–100.0%)")
        self.assertIsNone(wilson(0, 0))
        with self.assertRaises(ValueError):
            wilson(2, 1)

    def test_preserves_vowel_signs_and_checks_page(self) -> None:
        self.assertNotEqual(normalize("\u0915\u093f"), normalize("\u0915\u0940"))
        case = dict(id="a", title="A", body=["Introduction", "Gate seven"], answer="seven", page=2)
        source = dict(id="a", title="A", origin="ocr", page=2, text="Gate seven")
        self.assertTrue(citation(case, source, "seven"))
        for change in (dict(id="b"), dict(page=1), dict(text="seven more"), dict(origin="note")):
            self.assertFalse(citation(case, {**source, **change}, "seven"))
        image = dict(id="a", title="A", body={"image": "Gate seven"}, answer="seven")
        self.assertTrue(citation(image, dict(source, page=1), "seven"))
        self.assertFalse(citation(image, dict(source, page=None), "seven"))

    def test_unsupported_assertion_and_missing_rank_count_as_failures(self) -> None:
        rows = [
            dict(
                expected="x",
                exact=True,
                grounded=False,
                mode="answer",
                sources=[],
                searches=[dict(rank=None), dict(rank=5)],
            ),
            dict(abstained=False, mode="answer", sources=[dict(supported=False)]),
        ]
        scores = summarize(rows)
        self.assertEqual(scores["abstention"], [0, 1])
        self.assertEqual(scores["citations"], [0, 1])
        self.assertEqual(scores["grounded"], [0, 1])
        self.assertEqual(scores["top5"], [1, 2])
