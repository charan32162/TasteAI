import unittest
from decimal import Decimal

from tasteai.budget import price_allowed
from tasteai.evidence_discovery import (
    _candidate_scores, _dietary_conflict_in_sources, _within_budget, price_origin,
)
from tasteai.engine import parse_intent, rank_dishes
from tasteai.tests.test_engine import dish, profile


class RequestTests(unittest.TestCase):
    def test_named_target_and_exclusions_survive_refinement(self):
        parsed = parse_intent("dosa without onion, less spicy, no paneer, no egg")
        self.assertEqual(parsed["dish_terms"], ["dosa"])
        self.assertIn("onion", parsed["avoid"])
        self.assertTrue({"paneer", "egg"} <= set(parsed["exclude_proteins"]))
        self.assertEqual(parsed["spice_level"], "low")

    def test_reference_is_not_a_target(self):
        parsed = parse_intent("I love Chicken 65 but I want a vegetarian alternative.")
        self.assertFalse(parsed["contradictions"])
        self.assertIsNone(parsed["protein"])
        self.assertEqual(parsed["reference_dish"], "chicken 65")
        self.assertEqual(parsed["required_ingredients"], [])
        self.assertTrue(rank_dishes([dish()], profile(), [], [], parsed))

    def test_under_and_within_differ_at_boundary(self):
        for op in ("under", "below", "less than", "up to", "maximum", "within"):
            with self.subTest(op=op):
                rows = rank_dishes([dish(price=200)], profile(), [], [], parse_intent(op + " ₹200"))
                self.assertEqual(bool(rows), op in {"up to", "maximum", "within"})

    def test_price_precision_and_scope(self):
        intent = parse_intent("under ₹200, within ₹200", 300)
        self.assertTrue(price_allowed(intent, Decimal("199.99")))
        self.assertFalse(price_allowed(intent, 200))
        price = {"amount": None, "minimum": "120", "maximum": "200", "currency": "INR", "state": "known"}
        self.assertEqual(_within_budget(price, intent), "price_over_budget")
        self.assertEqual(_within_budget(price, parse_intent("up to 200")), "eligible")
        self.assertFalse(price_allowed(intent, None))
        self.assertTrue(parse_intent("between 100 and 200, under 100")["contradictions"])
        self.assertEqual(parse_intent("₹200 lopala dinner suggest chey")["budget_max"], 200)
        self.assertEqual(parse_intent("for 3 people under 400 per person")["budget_scope"], "person")
        for text in ("for 3 people under 400", "total ₹400", "under 400 for two"):
            self.assertFalse(rank_dishes([dish()], profile(), [], [], parse_intent(text)), text)

    def test_compounds_and_missing_evidence(self):
        coconut = dish(ingredients=["rice", "coconut milk"])
        milk = dish("dairy", ingredients=["rice", "milk powder"])
        stock = dish("stock", ingredients=["chicken stock"])
        for text in ("vegan", "no milk"):
            self.assertTrue(rank_dishes([coconut], profile(), [], [], parse_intent(text)))
            self.assertFalse(rank_dishes([milk], profile(), [], [], parse_intent(text)))
        self.assertFalse(rank_dishes([stock], profile(), [], [], parse_intent("vegetarian")))
        coconut.attributes["ingredients_complete"] = False
        self.assertFalse(rank_dishes([coconut], profile(), [], [], parse_intent("no paneer")))

    def test_required_method_and_attribute_need_evidence(self):
        item = dish(attributes={"spice": 7})
        for query in ("must be crispy", "no deep frying", "no paneer, with paneer"):
            self.assertFalse(rank_dishes([item], profile(), [], [], parse_intent(query)), query)
        item.attributes.update(deep_fried=False, preparation_complete=True, crunch=9)
        result = rank_dishes([item], profile(), [], [], parse_intent("must be crispy, no deep frying"))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["eligibility_scope"], "synthetic_tags")

    def test_named_target_and_preparation_require_support(self):
        item = dish(name="Chicken curry", ingredients=["chicken"], vegetarian=False)
        target = parse_intent("Chicken 65 under 250")
        self.assertEqual(target["target_dish"], "chicken 65")
        self.assertFalse(rank_dishes([item], profile(), [], [], target))
        item.name = "Chicken 65"
        self.assertTrue(rank_dishes([item], profile(), [], [], target))
        for query in ("no frying", "not fried", "must be steamed", "steamed only"):
            self.assertFalse(rank_dishes([item], profile(), [], [], parse_intent(query)), query)
        item.attributes.update(preparation_complete=True, steamed=True, fried=False)
        self.assertTrue(rank_dishes([item], profile(), [], [], parse_intent("steamed only, no frying")))
        item.attributes["deep_fried"] = True
        self.assertFalse(rank_dishes([item], profile(), [], [], parse_intent("not fried")))

    def test_conflicting_secondary_source_cannot_be_hidden(self):
        row = {"food_type": "veg", "dish_name": "Bowl", "dietary_attributes": ["vegetarian"]}
        for extra in ({"food_type": "non_veg"}, {"description": "rice with chicken stock"}):
            self.assertTrue(_dietary_conflict_in_sources([row, {**row, **extra}], parse_intent("veg"), set()))
        coconut = {**row, "description": "coconut milk"}
        self.assertFalse(_dietary_conflict_in_sources([coconut], parse_intent(""), {"vegan"}))
        self.assertTrue(_dietary_conflict_in_sources([row, {**row, "description": "cream"}],
                                                    parse_intent(""), {"vegan"}))

    def test_price_origin_and_soft_target_across_rankers(self):
        user = profile()
        user.features["price_sensitivity"] = 6
        unknown = rank_dishes([dish()], user, [], [], parse_intent(""))[0]
        self.assertIsNone(unknown["components"]["price"])
        intent = parse_intent("around 200, under 250")
        self.assertEqual(intent["budget_target"], 200)
        self.assertIsNone(parse_intent("around 200, under 200")["budget_target"])
        self.assertEqual(parse_intent("around 200", 200)["budget_target"], 200)
        self.assertIsNone(parse_intent("around 85, between 100 and 250")["budget_target"])
        rows = rank_dishes([dish("cheap", price=80), dish("near", price=201)], user, [], [], intent)
        self.assertEqual(rows[0]["dish_id"], "near")
        row = {"price": {"state": "known", "amount": "80", "currency": "INR"},
               "evidence_state": "verified", "source_type": "schema_org_jsonld",
               "freshness": {"state": "fresh"}, "availability": {"state": "unknown"}}
        self.assertEqual(price_origin(row), "verified_observation")
        self.assertEqual(price_origin({**row, "source_type": "user_captured_menu_photo"}), "user_provided")
        self.assertEqual(price_origin({**row, "price": {"state": "unknown"}}), "unknown")
        def score(amount):
            row["price"]["amount"] = str(amount)
            return _candidate_scores(row, intent, None, {"price_fit": 1})["price_fit"]
        self.assertGreater(score(201), score(80))
