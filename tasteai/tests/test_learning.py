import math
import unittest
from datetime import datetime, timedelta, timezone

from tasteai.engine import parse_intent, rank_dishes
from tasteai.learning import fit, personalize, vector
from tasteai.models import FoodEvent, FoodMemory
from tasteai.tests.test_engine import dish, profile

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def event(rating=5, age=1, user=1, kind="tried"):
    return FoodEvent(user_id=user, dish_id="rated", kind=kind, rating=rating,
                     created_at=NOW - timedelta(days=age))


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.dishes = [dish("rated"), dish("similar"), dish("expensive", price=1000)]
        self.person = profile()

    def test_signed_feedback_and_recency(self):
        def score(events):
            weights, _ = fit(self.dishes, 1, events, NOW)
            return weights.get(("ingredient", "chickpeas"), 0.)
        self.assertGreater(score([event()]), score([event(age=100)]))
        self.assertGreater(score([event()]), score([event(None, kind="save")]))
        self.assertLess(score([event(1)]), 0)
        self.assertLess(score([event(None, kind="reject")]), 0)
        self.assertEqual(score([event(3)]), 0)
        self.assertEqual(score([event(None)]), 0)

    def test_scoped_cold_start_and_latest_feedback(self):
        self.assertEqual(fit(self.dishes, 1, [event(user=2)], NOW), ({}, 0))
        self.assertEqual(fit(self.dishes, 1, [], NOW), ({}, 0))
        latest = event(1)
        latest.created_at = latest.created_at.replace(tzinfo=None)
        self.assertEqual(fit(self.dishes, 1, [latest, event(5, age=9)], NOW),
                         fit(self.dishes, 1, [latest], NOW))

    def test_explicit_spice_can_be_omitted(self):
        features = vector(self.dishes[0], include_spice=False)
        self.assertFalse(any(key[0] == "spice" for key in features))
        self.assertAlmostEqual(math.sqrt(sum(v*v for v in features.values())), 1.)

    def test_adjustment_is_bounded_and_cannot_restore_filtered_items(self):
        rows = rank_dishes(self.dishes, self.person, [], [], parse_intent("under 150"))
        personalize(rows, self.dishes, self.person, [event(1)], NOW, .3, "auto")
        self.assertEqual({row["dish_id"] for row in rows}, {"rated", "similar"})
        row = next(row for row in rows if row["dish_id"] == "similar")
        trace = row["explanation"]["ranking_trace"]["feedback_model"]
        self.assertLess(trace["adjustment"], 0)
        self.assertLessEqual(abs(trace["adjustment"]), 12)
        self.assertEqual(trace["base_score"] + trace["adjustment"], row["match_percent"])
        self.assertIn("feedback", row["why"][-1])

    def test_filtered_candidates_keep_historical_training_context(self):
        candidates = self.dishes[1:2]
        rating = event(5)
        expected = fit(self.dishes, 1, [rating], NOW)
        self.assertEqual(expected[1], 1)
        rating.learning_context = {"enabled": True, "dish": {
            "id": "rated", "cuisine": self.dishes[0].cuisine, "ingredients": self.dishes[0].ingredients,
            "attributes": self.dishes[0].attributes}}
        self.assertEqual(fit(candidates, 1, [rating], NOW), expected)
        self.assertEqual(fit(candidates, 2, [rating], NOW), ({}, 0))
        rating.learning_context = {"enabled": False}
        self.assertEqual(fit(self.dishes, 1, [rating], NOW), ({}, 0))

    def test_learned_spice_changes_order_and_mixed_spice_has_no_weight(self):
        mild = dish("mild", "Z", attributes={"spice": 2})
        hot = dish("hot", "A", attributes={"spice": 9})
        self.person.features["spice"] = 2
        self.person.feature_provenance = {"spice": "learned"}
        rows = rank_dishes([hot, mild], self.person, [], [], parse_intent(""))
        self.assertEqual(rows[0]["dish_id"], mild.id)
        self.assertGreater(rows[0]["components"]["taste"], rows[1]["components"]["taste"])
        self.person.feature_provenance = {"spice": "mixed"}
        rows = rank_dishes([hot, mild], self.person, [], [], parse_intent(""))
        self.assertTrue(all(r["components"]["taste"] is None for r in rows))

    def test_temporary_rules_expire_and_stay_account_scoped(self):
        now = datetime.now(timezone.utc)
        m = FoodMemory(user_id=1, permanence="temporary", subject="chickpeas",
                       expires_at=now + timedelta(hours=1))
        def search():
            return rank_dishes(self.dishes, self.person, [], [m], parse_intent(""))
        self.assertFalse(search())
        m.user_id = 2
        self.assertTrue(search())
        m.user_id = 1
        m.expires_at = now - timedelta(minutes=1)
        self.assertTrue(search())

    def test_personalization_uses_full_history_after_shortlisting(self):
        rating = event()
        rating.created_at = datetime.now(timezone.utc)
        kwargs = dict(profile=self.person, events=[rating], memories=[], intent=parse_intent("under 150"))
        full = rank_dishes(self.dishes, **kwargs)
        filtered = rank_dishes(self.dishes[1:], **kwargs, learning_dishes=self.dishes)
        expected = next(row for row in full if row["dish_id"] == "similar")
        self.assertEqual([row["dish_id"] for row in filtered], ["similar"])
        self.assertEqual(filtered[0]["explanation"]["ranking_trace"]["feedback_model"],
                         expected["explanation"]["ranking_trace"]["feedback_model"])

    def test_engine_integration(self):
        recent = event(1)
        recent.created_at = datetime.now(timezone.utc)
        rows = rank_dishes(self.dishes, self.person, [recent], [], parse_intent("under 150"))
        similar = next(row for row in rows if row["dish_id"] == "similar")
        self.assertIn("feedback_model", similar["explanation"]["ranking_trace"])
