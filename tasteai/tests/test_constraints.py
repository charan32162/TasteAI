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
