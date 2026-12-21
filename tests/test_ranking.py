import unittest

import server
from evaluation.search import summarize


class RankingTests(unittest.TestCase):
    def score(self, title, query, hybrid=True):
        item = dict(title=title, note="", url="", filename="", kind="note", tags=[])
        return server.search_score(item, query.split(), [], hybrid=hybrid)[0]

    def test_incidental_title_match_does_not_beat_a_strong_passage(self):
        partial = self.score("Class schedule", "class registration location")
        self.assertLess(0.06 * partial + 0.20, 0.60)

    def test_all_terms_keep_full_weight(self):
        for title, query in [("Boarding pass", "boarding pass"), ("Locker 123", "123"),
                             ("Train ticket", "ticket train"), ("Train ticket", "train train")]:
            with self.subTest(query=query):
                self.assertEqual(self.score(title, query), self.score(title, query, hybrid=False))

    def test_keyword_only_and_empty_queries(self):
        self.assertEqual(self.score("Conference", "conference venue", hybrid=False), 12)
        self.assertEqual(self.score("Conference", ""), 0)
        self.assertEqual(self.score("Conference", "garden plants"), 0)

    def test_ranking_summary_counts_misses(self):
        examples = [dict(group=group, query=group) for group in ("paraphrase", "mixed", "exact")]
        result = summarize(examples, dict(paraphrase=None, mixed=2, exact=1))
        self.assertEqual(result["overall"], dict(queries=3, top1=1, top5=2, mrr=0.5))
