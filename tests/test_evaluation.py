import unittest

import chat
from evaluation.run import normalize, regressions, supported


class ScoringTests(unittest.TestCase):
    def test_citation_must_match_source_and_evidence(self):
        case = dict(body=["Intro", "Meet in room 32."], title="Guide", page=2, answer="32")
        source = dict(item_id="abc", title="Guide", page=2, origin="ocr", text="Meet in room 32.")
        self.assertTrue(supported(case, "abc", source, "32"))
        for change in [dict(page=1), dict(item_id="xyz"), dict(text="Meet in room"),
                       dict(origin="web"), dict(text="Other room 32.")]:
            with self.subTest(change=change):
                self.assertFalse(supported(case, "abc", {**source, **change}, "32"))
        self.assertFalse(supported(case, "abc", source, "2"))

    def test_normalization_preserves_time(self):
        self.assertEqual(normalize("2:30 PM."), normalize("2:30 pm"))
        self.assertNotEqual(normalize("2:30 PM"), normalize("2:30 AM"))

    def test_abstain_without_passages(self):
        result = chat.answer_question("Who?", [], None)
        self.assertEqual(result["mode"], "no_answer")
        self.assertFalse(result["sources"])

    def test_regression_gate_rejects_missing_citations_and_small_sets(self):
        scores = {"semantic@1": [14, 16], "combined@1": [14, 16], "combined@5": [14, 16],
                  "grounded_exact": [9, 10], "citations": [9, 9], "abstention": [5, 5]}
        self.assertEqual(regressions(scores), [])
        for key, value in [("citations", [0, 0]), ("citations", [8, 9]), ("combined@1", [8, 16]),
                           ("abstention", [4, 4]), ("grounded_exact", [0, 10])]:
            self.assertIn(key, regressions({**scores, key: value}))
