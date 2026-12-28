"""Mandatory evidence checks, separate from ranking and restaurant availability."""

import json
import unittest
from datetime import date

from tasteai.budget import price_allowed
from tasteai.food_request import parse_intent
from tasteai.knowledge import load
from tasteai.knowledge.schema import Price
from tasteai.knowledge.screen import screen


class ReferenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load()

    def compatible(self, query):
        intent = parse_intent(query)
        results = {key: screen(self.catalog, key, intent) for key in self.catalog.preparations}
        self.assertFalse(any(r.eligible for r in results.values()), "pilot is pending human review")
        return {key for key, result in results.items() if not result.blockers}

    def test_reference_is_not_a_required_protein(self):
        intent = parse_intent("I love Chicken 65. Give me something vegetarian without paneer, "
                              "but keep the crispiness and spicy flavor.")
        self.assertEqual(intent["reference_dish"], "chicken 65")
        self.assertFalse(screen(self.catalog, "p02", intent).blockers)
        self.assertIn("diet_conflict", screen(self.catalog, "p01", intent).blockers)
        traits = [{c.dimension for c in self.catalog.preparations[k].sensory} for k in ("p01", "p02")]
        self.assertTrue({"chilli_heat", "exterior_crispiness"} <= traits[0] & traits[1])
        # Description overlap cannot establish a mandatory intensity.
        strict = parse_intent("Vegetarian alternative to Chicken 65 excluding paneer "
                              "but must be crispy and spicy")
        self.assertEqual(set(screen(self.catalog, "p02", strict).blockers),
                         {"attribute_unverified:crunch", "attribute_unverified:spice"})

    def test_shared_batter_different_texture(self):
        crisp, soft = self.catalog.variants("plain dosa")
        self.assertEqual(crisp.components, soft.components)
        self.assertNotEqual(crisp.scope, soft.scope)
        self.assertEqual(crisp.sensory[0].dimension, "exterior_crispiness")
        self.assertEqual((soft.sensory[0].dimension, soft.sensory[0].part), ("softness", "whole"))
        self.assertEqual(self.compatible("plain dosa"), {"p04", "p05"})
        self.assertEqual(self.compatible("masala dosa"), {"p06"})

    def test_cooking_change_without_inventing_flavor(self):
        self.assertEqual(self.compatible("Gobi 65 no deep frying"), {"p03"})
        self.assertEqual(self.compatible("Gobi 65 baked only"), {"p03"})
        self.assertFalse(self.compatible("Gobi 65 grilled only"))
        self.assertFalse(self.compatible("Gobi 65 no deep frying without egg"))
        self.assertFalse(self.compatible("Gobi 65 baked only must be spicy"))
        self.assertEqual(self.compatible("no frying"), {"p03", "p04", "p05"})
        self.assertTrue({"kashmiri_chilli", "turmeric"} <= self.catalog.composition["p02"].present
                        & self.catalog.composition["p03"].present)

    def test_incomplete_components_never_confirm_absence(self):
        for key in ("p01", "p03"):
            for term in ("egg", "paneer", "peanuts", "unlisted spice"):
                with self.subTest(key=key, term=term):
                    result = screen(self.catalog, key, parse_intent("without " + term))
                    self.assertTrue(any(b.startswith("exclusion_unverified") for b in result.blockers))
        self.assertFalse(self.compatible("dosa without unlisted spice"))

    def test_diet_compounds_and_multiple_restrictions(self):
        for query, keys in (
            ("vegetarian Gobi 65 without paneer and egg", {"p02"}),
            ("vegan Gobi 65", {"p02"}),
            ("vegetarian dosa without peanuts", {"p04", "p05", "p06"}),
            ("vegan dosa without milk", {"p04", "p05"}),
            ("dosa without dairy", {"p04", "p05"}),
            ("no meat", {"p02", "p04", "p05", "p06"}),
            ("dosa without rice", set()),
            ("dosa without coconut", {"p06"}),
            ("dosa with ghee", {"p06"}),
            ("Gobi 65 without garlic", set()),
            ("vegan with egg", set()),
            ("chicken 65 without chicken", set()),
            ("Gobi 65 no paneer under ₹200", set()),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.compatible(query), keys)

    def test_allergy_and_venue_abstention(self):
        self.assertFalse(self.compatible("dosa for someone allergic to peanuts"))
        self.assertFalse(self.compatible("dosa near me"))
        self.assertFalse(self.compatible("dosa for dinner"))

    def test_no_price_means_no_budget_match(self):
        for limit in ("under ₹200", "within ₹200", "between ₹50 and ₹200"):
            self.assertFalse(self.compatible(limit))
            self.assertIn("price_unverified", screen(self.catalog, "p02", parse_intent(limit)).blockers)


class PriceEvidence(unittest.TestCase):
    # Synthetic fixtures only. These are never attached to a pilot preparation.
    example = dict(inr=200, unit="plate", location="fixture", source="test",
                   observed_on="2026-01-01", valid_until="2026-01-03")
    context = dict(location="fixture", unit="plate", on=date(2026, 1, 2))

    def price(self, kind, **changes):
        return Price.model_validate_json(json.dumps(dict(self.example, kind=kind, **changes)))

    def test_unverified_amounts_cannot_match(self):
        for kind in ("synthetic", "estimated", "user_provided"):
            price = self.price(kind)
            self.assertIsNone(price.current(**self.context))
            self.assertFalse(price_allowed(parse_intent("within ₹200"), price.current(**self.context)))

    def test_only_scoped_current_observations(self):
        price = self.price("observed")
        for change in ({"on": date(2025, 12, 31)}, {"on": date(2026, 1, 4)},
                       {"location": "elsewhere"}, {"unit": "piece"}):
            self.assertIsNone(price.current(**{**self.context, **change}))
        value = price.current(**self.context)
        self.assertTrue(price_allowed(parse_intent("within ₹200"), value))
        self.assertFalse(price_allowed(parse_intent("under ₹200"), value))

    def test_invalid_price_metadata(self):
        with self.assertRaises(ValueError):
            self.price("unknown")
        for change in ({"inr": -1}, {"unit": None}, {"location": None}, {"source": None},
                       {"valid_until": "2025-12-31"}, {"observed_on": None}):
            with self.assertRaises(ValueError):
                self.price("observed", **change)
