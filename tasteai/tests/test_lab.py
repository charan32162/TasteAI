import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tasteai.lab import catalog_index, router, similar_scores


class RankingLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = FastAPI()
        app.include_router(router)
        cls.client = TestClient(app)

    def experiment(self, **body):
        response = self.client.post("/api/v1/lab/compare", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_all_methods_obey_eligibility_and_emit_finite_scores(self):
        result = self.experiment(query="vegan rice", budget_max=250)
        self.assertEqual(result["source"], "fictional_demo")
        self.assertEqual(result["dimensions"], 48)
        self.assertEqual(set(result["methods"]), {"lexical", "semantic", "hybrid", "reranked", "personalized"})
        index = catalog_index()
        for key, rows in result["methods"].items():
            self.assertGreaterEqual(result["stage_ms"][key], 0)
            self.assertTrue(rows)
            for row in rows:
                self.assertLessEqual(row["price"], 250)
                self.assertTrue(0 < row["score"] <= 1)
                item = index.items[index.lookup[row["id"]]]
                self.assertEqual(item.attributes["dataset_metadata"]["diet"], "vegan")

    def test_abstention_and_no_unrelated_hits_on_unknown_term(self):
        for query in ("peanut allergy", "zzzxqv", "chicken biryani under 10"):
            self.assertFalse(any(self.experiment(query=query)["methods"].values()))

    def test_reproducible_and_separate_test_preference(self):
        mild = self.experiment(query="rice", spice=0)["methods"]
        spicy = self.experiment(query="rice", spice=10)["methods"]
        self.assertEqual(mild, self.experiment(query="rice", spice=0)["methods"])
        self.assertNotEqual(mild.pop("personalized"), spicy.pop("personalized"))
        self.assertEqual(mild, spicy)

    def test_supported_results_need_both_eligibility_and_shared_terms(self):
        from tasteai.lab import supported_hits
        index = catalog_index()
        hits = [(0, .99), (1, .6)]
        self.assertEqual(supported_hits(index, "zzzxqv", hits, {0, 1}), [])
        self.assertEqual(supported_hits(index, index.items[1].name, hits, {1}), [hits[1]])
        filtered = self.experiment(query="non-veg dinner between ₹100 and ₹1,000", budget_max=250)
        labels = {item.id: item.vegetarian for item in index.items}
        self.assertGreater(filtered["eligible"], 0)
        for rows in filtered["methods"].values():
            for row in rows:
                self.assertFalse(labels[row["id"]])
                self.assertTrue(100 <= row["price"] <= 250)

    def test_similarity_cosine_is_symmetric_and_bounded(self):
        a, b = catalog_index().items[:2]
        scores = similar_scores(a.id)
        self.assertAlmostEqual(scores[a.id], 1)
        self.assertAlmostEqual(scores[b.id], similar_scores(b.id)[a.id])
        self.assertTrue(all(-1 <= score <= 1 for score in scores.values()))
        self.assertEqual(similar_scores("missing"), {})

    def test_reject_user_fields_and_out_of_range_inputs(self):
        for body in ({"query": "rice", "user_id": 1}, {"query": "  "}, {"query": "a" * 121},
                     {"query": "rice", "spice": 11}, {"query": "rice", "budget_max": -1}):
            self.assertEqual(self.client.post("/api/v1/lab/compare", json=body).status_code, 422)
