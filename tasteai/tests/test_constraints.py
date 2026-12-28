import unittest

from tasteai.engine import group_recommendations, parse_intent, rank_dishes
from tasteai.tests.test_engine import dish, profile


class ConstraintTests(unittest.TestCase):
    def test_allergy_variants_abstain(self):
        for query in ("nut allergies", "milk-free", "allergen free", "lactose intolerant"):
            with self.subTest(query=query):
                intent = parse_intent(query)
                self.assertTrue(intent["unsupported_constraints"])
                self.assertFalse(rank_dishes([dish()], profile(), [], [], intent))

    def test_multi_exclusions_and_aliases(self):
        dishes = [dish(str(i), ingredients=[ingredient]) for i, ingredient in enumerate(
            ["onion", "garlic paste", "groundnuts", "eggs", "eggplant"]
        )]
        intent = parse_intent("without onions, garlic, peanuts and egg under 150")
        result = rank_dishes(dishes, profile(), [], [], intent)
        self.assertEqual([row["dish_id"] for row in result], ["4"])

    def test_missing_information_abstains_for_strict_requests(self):
        for ingredients in ([], ["unknown"], ["rice", ""]):
            item = dish()
            item.ingredients = ingredients
            for query in ("vegan", "no chicken", "exclude garlic"):
                with self.subTest(query=query, ingredients=ingredients):
                    self.assertFalse(rank_dishes([item], profile(), [], [], parse_intent(query)))

    def test_profile_exclusions_override_likes(self):
        person = profile()
        person.liked_ingredients = ["almonds"]
        person.disliked_ingredients = ["nuts"]
        self.assertFalse(rank_dishes([dish(ingredients=["almonds"])], person, [], [], parse_intent("")))

    def test_vegetarian_metadata_cannot_override_listed_meat(self):
        item = dish(ingredients=["chicken stock"])
        self.assertFalse(rank_dishes([item], profile(), [], [], parse_intent("vegetarian")))

    def test_group_uses_same_vegan_gate(self):
        person = dict(query="", dietary_restrictions=["vegan"], ingredient_exclusions=[],
                      budget_max=None, use_my_taste_profile=False)
        group = [dict(person, name=name) for name in ("A", "B")]
        result = group_recommendations([dish(ingredients=["milk powder"])], group, profile(), [])
        self.assertTrue(result["no_compatible_options"])

    def test_negated_spice_is_not_a_contradiction(self):
        self.assertFalse(parse_intent("less spicy")["contradictions"])
        self.assertTrue(parse_intent("mild and very spicy")["contradictions"])

    def test_named_dish_and_stricter_budget(self):
        intent = parse_intent("biriyani under 150", 500)
        dishes = [dish("a", "Veg Biryani"), dish("b", "Veg Biryani", 180), dish("c", "Veg Curry")]
        self.assertEqual([x["dish_id"] for x in rank_dishes(dishes, profile(), [], [], intent)], ["a"])

    def test_diversity_preserves_budget_and_top_pick(self):
        items = [dish(str(i), name=str(i)) for i in range(4)]
        items[2].cuisine = "Andhra"
        items[3].price_inr = 900
        rows = rank_dishes(items, profile(), [], [], parse_intent("surprise under 200"))
        self.assertEqual([x["dish_id"] for x in rows], ["0", "2", "1"])
        self.assertTrue(rows[1]["explanation"]["ranking_trace"]["diversity_promoted"])

    def test_refinement_preserves_stricter_budget(self):
        self.assertEqual(parse_intent("under 400, under 250", 500)["budget_max"], 250)

    def test_dinner_refinement_keeps_hard_limits(self):
        intent = parse_intent("spicy vegetarian dinner under ₹250, less spicy, no paneer")
        self.assertTrue(intent["vegetarian"])
        self.assertEqual(intent["meal_type"], "main_course")
        self.assertEqual(intent["spice_level"], "low")
        self.assertFalse(intent["contradictions"])
        self.assertEqual(intent["budget_max"], 250)
        self.assertIn("paneer", intent["exclude_proteins"])

    def test_rupee_notation(self):
        for form in ("₹1000", "₹1,000", "Rs 1,000", "Rs. 1,000", "INR 1000",
                     "INR 1,000", "1000 rupees", "1,000 rupees", "under 1k"):
            with self.subTest(form=form):
                self.assertEqual(parse_intent(form)["budget_max"], 1000)
        for query, amount in [("below 2k", 2000), ("under ₹1.5k", 1500),
                              ("₹1,00,000", 100000), ("₹10,000", 10000),
                              ("less than ₹300", 300), ("within my budget of ₹250", 250)]:
            self.assertEqual(parse_intent(query)["budget_max"], amount)
        self.assertFalse(parse_intent("less than ₹300")["budget_max_inclusive"])
        self.assertEqual(parse_intent("around ₹1,200")["budget_target"], 1200)

    def test_bad_prices_and_conflicting_ranges_abstain(self):
        for value in ("₹1,00", "₹1,0,00", "₹-20", "-₹20", "₹0", "0", "₹999999",
                      "₹100.50", "₹1, 000", "₹2 lakh", "₹5.5.2"):
            with self.subTest(value=value):
                intent = parse_intent("dinner under " + value)
                self.assertIn("budget", intent["contradictions"])
                self.assertEqual(rank_dishes([dish()], profile(), [], [], intent), [])
        self.assertIn("budget", parse_intent("from ₹300 to ₹500", 200)["contradictions"])

    def test_range_intersection(self):
        self.assertEqual(parse_intent("dinner for 2 people under ₹500 per person")["budget_max"], 500)
        for text in ("between ₹100 and ₹250", "from 100 to 250", "₹100 to ₹250"):
            intent = parse_intent(text, 200)
            items = [dish(str(v), price=v) for v in [99, 100, 200, 201, 250]]
            rows = rank_dishes(items, profile(), [], [], intent)
            self.assertEqual({r["price_inr"] for r in rows}, {100, 200})

    def test_diet_conflicts_and_saved_profile(self):
        for q in ["vegan mutton", "nonveg vegetarian", "non veg no meat", "vegan paneer"]:
            self.assertTrue(parse_intent(q)["contradictions"], q)
        person = profile()
        person.dietary_restrictions = ["vegetarian"]
        self.assertFalse(rank_dishes([dish()], person, [], [], parse_intent("non-veg")))
        self.assertEqual(parse_intent("veg only, no onion no garlic")["avoid"], ["garlic", "onion"])
        self.assertEqual(parse_intent("chicken nahi chahiye")["exclude_proteins"], ["chicken"])
        self.assertFalse(parse_intent("non vegetarian chicken")["vegetarian"])
