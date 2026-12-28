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

    def test_reference_across_sentences_and_natural_requests(self):
        for intro, title in (("I love", "Chicken 65"), ("I enjoy", "Hyderabadi Chicken Dum Biryani"),
                             ("My favourite is", "Fish and Chips"), ("I really like", "Chicken Tikka Masala")):
            for joiner in (". ", "! ", "? ", "; ", " — ", ", but ", " but ", ".\n", ": "):
                query = (intro + " " + title + joiner + "Give me something vegetarian without paneer, "
                         "but keep the crispiness and spicy flavor.")
                with self.subTest(query=query):
                    parsed = parse_intent(query)
                    self.assertEqual(parsed["reference_dish"], title.lower())
                    self.assertIsNone(parsed["target_dish"])
                    self.assertEqual(parsed["required_ingredients"], [])
                    self.assertEqual(parsed["excluded_ingredients"], ["paneer"])
                    self.assertTrue(parsed["vegetarian"])
                    self.assertEqual(parsed["attribute_targets"], {"crunch": "high", "spice": "high"})
                    self.assertFalse(parsed["contradictions"])

    def test_reference_boundaries_preserve_prices_and_exclusions(self):
        for bound, inclusive in (("under", False), ("below", False), ("less than", False),
                                 ("within", True), ("maximum", True), ("up to", True),
                                 ("between ₹150 and", True), ("for under", False)):
            for exclusion in ("without", "excluding", "avoid", "no", "except"):
                price, omit = bound + " ₹200", exclusion + " paneer and onion"
                for tail in (price + " " + omit, omit + " " + price):
                    with self.subTest(tail=tail):
                        parsed = parse_intent("Vegetarian alternative to Chicken 65 " + tail)
                        self.assertEqual(parsed["reference_dish"], "chicken 65")
                        self.assertEqual(parsed["budget_max"], 200)
                        self.assertEqual(parsed["budget_max_inclusive"], inclusive)
                        if bound.startswith("between"):
                            self.assertEqual(parsed["budget_min"], 150)
                        self.assertEqual(set(parsed["excluded_ingredients"]), {"paneer", "onion"})
                        self.assertFalse(parsed["required_ingredients"])
                        self.assertFalse(parsed["contradictions"])

    def test_reference_target_and_preparation_do_not_cross_clauses(self):
        intent = parse_intent("I like Chicken 65. Suggest a vegetarian tofu dish, avoid paneer. "
                              "Must be crispy and spicy, no deep frying.")
        self.assertEqual(intent["reference_dish"], "chicken 65")
        self.assertEqual(intent["required_ingredients"], ["tofu"])
        self.assertEqual(intent["excluded_ingredients"], ["paneer"])
        self.assertEqual(intent["preparation_restrictions"], ["no_deep_frying"])
        self.assertEqual(intent["mandatory_attributes"], {"crunch": "high", "spice": "high"})
        bowl = dish(name="Tofu bowl", ingredients=["tofu"], attributes={"crunch": 8, "spice": 8})
        self.assertFalse(rank_dishes([bowl], profile(), [], [], intent))
        bowl.attributes.update(preparation_complete=True, deep_fried=False)
        self.assertTrue(rank_dishes([bowl], profile(), [], [], intent))
        bowl.attributes["spice"] = 3
        self.assertFalse(rank_dishes([bowl], profile(), [], [], intent))

    def test_alternative_refinements_diet_and_compound_ingredients(self):
        for suffix in ("vegan except paneer", "vegan, no paneer", "vegan paneer vaddu",
                       "vegan paneer lekunda ₹200 lopala", "vegan excluding paneer; less spicy"):
            with self.subTest(suffix=suffix):
                parsed = parse_intent("Alternative to Fish and Chips " + suffix)
                self.assertEqual(parsed["reference_dish"], "fish and chips")
                self.assertTrue(parsed["vegan"])
                self.assertIn("paneer", parsed["excluded_ingredients"])
                items = [dish("coconut", ingredients=["coconut milk"]),
                         dish("dairy", ingredients=["milk powder"]), dish("meat", ingredients=["fish stock"])]
                rows = rank_dishes(items, profile(), [], [], parsed)
                self.assertEqual([r["dish_id"] for r in rows], ["coconut"])

    def test_reference_fails_closed_for_unresolved_or_conflicting_constraints(self):
        for tail in ("no", "excluding", "without", "within", "under ₹oops", "must be",
                     "no paneer with paneer", "with chicken", "between ₹300 and ₹200",
                     "must be charcoal-roasted", "must contain dragonfruit", "no paneer must be gluten-free"):
            with self.subTest(tail=tail):
                parsed = parse_intent("Vegetarian alternative to Chicken 65 " + tail)
                self.assertTrue(parsed["unsupported_constraints"] or parsed["contradictions"])
                self.assertFalse(rank_dishes([dish()], profile(), [], [], parsed))

    def test_reference_markers_preserve_dish_names_and_standalone_orders(self):
        for query, ref in (("Vegan substitute for Fish and Chips without garlic", "fish and chips"),
                           ("A vegetarian version of Chicken Tikka Masala under 200", "chicken tikka masala"),
                           ("Something like Chicken 65 but vegetarian no paneer", "chicken 65"),
                           ("I love Chilli Chicken! Can you suggest a vegan alternative?", "chilli chicken"),
                           ("A vegetarian replacement for Chicken-65, no eggs", "chicken-65"),
                           ("Alternative to Chicken 65 (vegetarian, no paneer)", "chicken 65")):
            with self.subTest(query=query):
                parsed = parse_intent(query)
                self.assertEqual(parsed["reference_dish"], ref)
                self.assertTrue(parsed["vegetarian"])
                self.assertFalse(parsed["required_ingredients"])
        self.assertEqual(parse_intent("Chicken 65 under ₹200")["target_dish"], "chicken 65")
        self.assertEqual(parse_intent("I want chicken biryani")["required_ingredients"], ["chicken"])

    def test_adjacent_restrictions_keep_separate_operands(self):
        for suffix in ("no garlic excluding paneer", "without garlic avoid paneer",
                       "except garlic no paneer", "avoid garlic, without paneer",
                       "exclude paneer and garlic must be crispy", "no paneer or garlic keep it spicy",
                       "garlic lekunda paneer vaddu", "paneer-free without garlic"):
            with self.subTest(suffix=suffix):
                intent = parse_intent("Vegetarian alternative to Chicken 65 " + suffix)
                self.assertEqual(intent["reference_dish"], "chicken 65")
                self.assertEqual(set(intent["excluded_ingredients"]), {"garlic", "paneer"})
                dishes = [dish("ok"), dish("garlic", ingredients=["garlic paste"]),
                          dish("paneer", ingredients=["paneer-potato dumplings"])]
                self.assertEqual([r["dish_id"] for r in rank_dishes(dishes, profile(), [], [], intent)], ["ok"])

    def test_positive_requirements_after_negative_clause_survive(self):
        prefix = "Vegetarian alternative to Chicken 65 "
        parsed = parse_intent(prefix + "without paneer, must include onion")
        self.assertEqual(parsed["required_ingredients"], ["onion"])
        self.assertEqual(parsed["excluded_ingredients"], ["paneer"])
        for conflict in ("no paneer must include paneer", "avoid garlic, must contain garlic"):
            parsed = parse_intent(prefix + conflict)
            self.assertTrue(parsed["contradictions"])
            self.assertFalse(rank_dishes([dish()], profile(), [], [], parsed))

    def test_soft_qualities_do_not_become_ingredients_after_an_exclusion(self):
        for tail in ("not too oily", "not too sour", "not too spicy"):
            parsed = parse_intent("Vegetarian alternative to Chicken 65, no garlic, " + tail)
            self.assertEqual(parsed["excluded_ingredients"], ["garlic"])
            self.assertIn("low", parsed["attribute_targets"].values())
        for subject in ("mushrooms", "biryani"):
            intent = parse_intent("I'm tired of " + subject)
            self.assertIn(subject, intent["avoid"])
            self.assertFalse(intent["required_ingredients"])
            self.assertIsNone(intent["target_dish"])
