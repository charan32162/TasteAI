import math
import unittest
from datetime import datetime, timedelta, timezone

from tasteai.engine import parse_intent, rank_dishes
from tasteai.learning import fit, personalize, vector
from tasteai.models import FoodEvent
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

    def test_engine_integration(self):
        recent = event(1)
        recent.created_at = datetime.now(timezone.utc)
        rows = rank_dishes(self.dishes, self.person, [recent], [], parse_intent("under 150"))
        similar = next(row for row in rows if row["dish_id"] == "similar")
        self.assertIn("feedback_model", similar["explanation"]["ranking_trace"])
