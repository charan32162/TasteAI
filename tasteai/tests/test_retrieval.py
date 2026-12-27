import unittest

from tasteai.evaluation.retrieval import metrics
from tasteai.rag import MenuBM25, reciprocal_rank_fusion


class RetrievalTests(unittest.TestCase):
    def test_alias_exact_title_beats_description(self):
        index = MenuBM25([("Chicken Biryani", "rice"), ("Rice", "chicken biryani")])
        exact, mention = index.score("Murgh Biriyani")
        self.assertEqual(exact, 1)
        self.assertGreater(exact, mention)
        self.assertEqual(index.score("inr"), [0, 0])
        self.assertEqual(MenuBM25([]).score("rice"), [])

    def test_rank_fusion_rewards_agreement_and_preserves_ties(self):
        scores = reciprocal_rank_fusion([1, 1, .5, 0], [0, 0, .8, 0])
        self.assertEqual(scores[0], scores[1])
        self.assertGreater(scores[2], scores[0])
        self.assertEqual(scores[3], 0)

    def test_metrics(self):
        self.assertEqual(metrics([], set()), {"empty_accuracy": 1})
        results = metrics([1, 2, 3], {2, 4})
        self.assertEqual(results["mrr"], .5)
        self.assertEqual(results["recall@5"], .5)
        self.assertEqual(results["precision@5"], .2)
