"""Regression cases for mandatory constraints on both sides of the review gate."""

import itertools

from tasteai.eligibility import required_supported
from tasteai.food_request import parse_intent
from tasteai.knowledge import load
from tasteai.knowledge.screen import screen
from tasteai.tests.test_food_knowledge import SnapshotFixture


class MandatoryRequests(SnapshotFixture):
    @classmethod
    def setUpClass(cls):
        cls.pilot = load()

    def setUp(self):
        super().setUp()
        for row in self.rows:
            row.update(review="accepted", decision="isolated test fixture")
        self.reviewed = self.stage()

    def test_only_binds_to_a_diet_or_protein_in_either_position(self):
        for word, field, expected in (
            ("vegetarian", "dietary_requirements", "vegetarian"),
            ("vegan", "dietary_requirements", "vegan"),
            ("plant-based", "dietary_requirements", "vegan"),
            ("chicken", "required_ingredients", "chicken"),
            ("eggs", "required_ingredients", "egg"),
        ):
            for phrase in (f"only {word}", f"{word} only"):
                with self.subTest(phrase=phrase):
                    intent = parse_intent(phrase + ", under ₹200!")
                    self.assertEqual(intent[field], [expected])
                    self.assertEqual(intent["budget_max"], 200)
                    self.assertFalse(intent["budget_max_inclusive"])
                    self.assertFalse(intent["unsupported_constraints"])
        self.assertTrue(screen(self.reviewed, "p04", parse_intent("Vegan only")).eligible)
        self.assertIn("diet_conflict", screen(self.reviewed, "p06", parse_intent("Only vegan")).blockers)
        for phrase in ("Only chicken", "Chicken only"):
            self.assertTrue(screen(self.reviewed, "p01", parse_intent(phrase)).eligible)
            self.assertIn("required_unverified:chicken", screen(self.reviewed, "p04", parse_intent(phrase)).blockers)

    def test_with_introduces_exclusions_and_validated_prices(self):
        for phrase in ("with no", "without"):
            intent = parse_intent(f"Dosa {phrase} onion or garlic.")
            self.assertEqual(intent["excluded_ingredients"], ["garlic", "onion"])
            self.assertEqual(intent["required_ingredients"], [])
            self.assertTrue(screen(self.reviewed, "p04", intent).eligible)
            self.assertIn("ingredient_conflict:onion", screen(self.reviewed, "p06", intent).blockers)
        for phrase, inclusive in (("a budget under", False), ("a budget of", True),
                                  ("budget up to", True), ("no more than", True)):
            intent = parse_intent(f"Dosa with rice, with no paneer, with {phrase} ₹200")
            self.assertEqual(intent["budget_max"], 200)
            self.assertEqual(intent["budget_max_inclusive"], inclusive)
            self.assertEqual(intent["required_ingredients"], ["rice"])
            self.assertEqual(intent["excluded_ingredients"], ["paneer"])
            self.assertEqual(screen(self.reviewed, "p04", intent).blockers, ("price_unverified",))
        intent = parse_intent("Vegan only with no onion with a budget under ₹200")
        self.assertEqual(intent["dietary_requirements"], ["vegan"])
        self.assertEqual(intent["excluded_ingredients"], ["onion"])
        self.assertEqual(screen(self.reviewed, "p04", intent).blockers, ("price_unverified",))

    def test_aversion_owns_its_ingredient_but_not_adjacent_requirements(self):
        for phrase in ("done with", "tired of", "bored of", "sick of"):
            for query in (f"I am {phrase} paneer, give me something vegetarian with rice",
                          f"Dosa with rice, I'm {phrase} paneer."):
                with self.subTest(query=query):
                    intent = parse_intent(query)
                    self.assertEqual(intent["required_ingredients"], ["rice"])
                    self.assertEqual(intent["excluded_ingredients"], ["paneer"])
                    self.assertEqual(intent["avoid"], ["paneer"])
                    self.assertTrue(screen(self.reviewed, "p04", intent).eligible)
        intent = parse_intent("I am done with chicken, suggest something under ₹200")
        self.assertEqual(intent["required_ingredients"], [])
        self.assertEqual(intent["excluded_ingredients"], ["chicken"])
        self.assertEqual(intent["budget_max"], 200)
        self.assertFalse(intent["budget_max_inclusive"])

    def test_modifiers_preserve_reference_methods_and_real_conflicts(self):
        intent = parse_intent("Alternative to Chicken 65 vegan only with no paneer, only grilled")
        self.assertEqual(intent["reference_dish"], "chicken 65")
        self.assertEqual(intent["dietary_requirements"], ["vegan"])
        self.assertEqual(intent["excluded_ingredients"], ["paneer"])
        self.assertEqual(intent["required_ingredients"], [])
        self.assertEqual(screen(self.reviewed, "p02", intent).blockers, ("method_unverified:grilled",))
        for query in ("Chicken only, no chicken", "Vegan only with chicken",
                      "I am done with paneer, must contain paneer"):
            self.assertTrue(parse_intent(query)["contradictions"])
        for query in ("only", "with", "with no", "with a budget", "only air fried", "air fried only",
                      "chicken only air fried", "vegan only with mystery paste", "with rice and mystery paste",
                      "only chicken and mysterious", "with no paneer, must be less oily"):
            with self.subTest(query=query):
                intent = parse_intent(query)
                self.assertTrue(intent["unsupported_constraints"])
                self.assertIn("clarification_required", screen(self.reviewed, "p02", intent).blockers)

    def test_all_ingredient_aliases_and_ordered_pairs(self):
        for alias, key in self.pilot.ingredient_names.items():
            intent = parse_intent(f"Dosa must include {alias}")
            self.assertEqual(intent["required_ingredients"], [self.pilot.ingredients[key].name], alias)
            self.assertFalse(intent["unsupported_constraints"], alias)
        names = [item.name for item in self.pilot.ingredients.values()]
        for first, second in itertools.permutations(names, 2):
            query = f"Dosa must include {first} and {second} without paneer under ₹200"
            intent = parse_intent(query)
            self.assertEqual(intent["required_ingredients"], sorted([first, second]), query)
            self.assertEqual(intent["excluded_ingredients"], ["paneer"], query)
            self.assertEqual(intent["budget_max"], 200, query)
            self.assertFalse(intent["budget_max_inclusive"], query)
            self.assertFalse(intent["unsupported_constraints"], query)

    def test_reported_ingredients_survive_and_block(self):
        for key, query, expected, missing in (
            ("p04", "Plain dosa must include rice and ghee.", {"rice", "ghee"}, "ghee"),
            ("p04", "Plain dosa must include ghee and rice.", {"rice", "ghee"}, "ghee"),
            ("p04", "Plain dosa must include coconut milk.", {"coconut milk"}, "coconut milk"),
            ("p04", "Plain dosa must include potato.", {"potato"}, "potato"),
            ("p04", "Dosa must include rice and peanuts.", {"rice", "peanut"}, "peanut"),
            ("p04", "Dosa with onion and garlic.", {"onion", "garlic"}, "garlic"),
            ("p02", "Gobi 65 must include garlic and onion.", {"garlic", "onion"}, "onion"),
        ):
            with self.subTest(query=query):
                intent = parse_intent(query)
                self.assertEqual(set(intent["required_ingredients"]), expected)
                self.assertFalse(intent["unsupported_constraints"])
                for catalog in (self.pilot, self.reviewed):
                    result = screen(catalog, key, intent)
                    self.assertIn(f"required_unverified:{missing}", result.blockers)
                    self.assertFalse(result.eligible)

    def test_permutations_and_separators(self):
        for cue in ("with", "must include", "must contain"):
            for items in itertools.permutations(("rice", "coconut oil", "urad dal")):
                for phrase in (", ".join(items), " and ".join(items), "{}, {}, and {}".format(*items)):
                    query = f"Plain dosa {cue} {phrase}, without egg and paneer."
                    with self.subTest(query=query):
                        intent = parse_intent(query)
                        self.assertEqual(intent["required_ingredients"], sorted(items))
                        self.assertEqual(intent["excluded_ingredients"], ["egg", "paneer"])
                        self.assertTrue(screen(self.reviewed, "p04", intent).eligible)

    def test_aliases_and_contradictory_clauses(self):
        for terms in ("బియ్యం and మినపప్పు", "biyyam, minapappu"):
            intent = parse_intent(f"Dosa without egg, with {terms} and no paneer")
            self.assertEqual(intent["required_ingredients"], ["rice", "urad dal"])
            self.assertTrue(screen(self.reviewed, "p04", intent).eligible)
        for terms in ("rice and neyyi without ghee", "నెయ్యి and rice, no neyyi",
                      "biyyam and salt without బియ్యం"):
            intent = parse_intent("dosa must include " + terms)
            self.assertIn("ingredient", intent["contradictions"])
            self.assertFalse(screen(self.reviewed, "p06", intent).eligible)

    def test_adjacent_clauses_keep_reference_budget_and_operands(self):
        query = ("Vegetarian alternative to Chicken 65 with garlic and ginger without egg, "
                 "must contain maida and lemon juice, no paneer under ₹200")
        intent = parse_intent(query)
        self.assertEqual(intent["reference_dish"], "chicken 65")
        self.assertEqual(intent["required_ingredients"], ["garlic", "ginger", "lemon juice", "wheat flour"])
        self.assertEqual(intent["excluded_ingredients"], ["egg", "paneer"])
        self.assertEqual(screen(self.reviewed, "p02", intent).blockers, ("price_unverified",))

    def test_compound_names_need_phrase_evidence_in_legacy_catalog(self):
        self.assertTrue(required_supported("rice | coconut milk", ["rice", "coconut milk"]))
        self.assertFalse(required_supported("rice | coconut | milk", ["coconut milk"]))
        self.assertFalse(required_supported("coconut milk", ["milk"]))
        self.assertFalse(required_supported("coconut milk", ["rice milk"]))
        self.assertTrue(required_supported("coconut-oil | urad dal", ["coconut oil", "urad dal"]))

    def test_unparsed_mandatory_operands_fail_closed(self):
        for head in ("Gobi 65 ", "Vegetarian alternative to Chicken 65 "):
            for tail in ("must include garlic and dragonfruit", "must contain an unknown ingredient",
                         "with garlic, mystery paste", "must contain", "must be", "must include garlic and",
                         "must be charcoal-roasted", "must be spicy and unexplained",
                         "must be baked and mysterious", "must be air fried", "must be less oily"):
                with self.subTest(head=head, tail=tail):
                    intent = parse_intent(head + tail)
                    self.assertTrue(intent["unsupported_constraints"])
                    self.assertIn("clarification_required", screen(self.reviewed, "p02", intent).blockers)

    def test_discovery_and_reference_require_the_same_evidence(self):
        for head in ("Gobi 65 ", "Alternative to Chicken 65 "):
            for tail in ("must be baked", "must be steamed", "must be soft", "must be crispy",
                         "must be crunchy", "must be spicy and soft", "must be non-fried",
                         "only grilled", "no deep frying"):
                with self.subTest(head=head, tail=tail):
                    intent = parse_intent(head + tail)
                    result = screen(self.reviewed, "p02", intent)
                    self.assertFalse(result.eligible)
                    self.assertTrue(result.blockers)
            mixed = parse_intent(head + "must be spicy and soft")
            self.assertEqual(mixed["mandatory_attributes"], {"spice": "high", "softness": "high"})
            self.assertEqual(set(screen(self.reviewed, "p02", mixed).blockers),
                             {"attribute_unverified:spice", "attribute_unverified:softness"})

    def test_method_conjunctions_are_individually_required(self):
        for clause in ("must be baked and steamed", "must be steamed, baked",
                       "must be steamed and must be baked"):
            intent = parse_intent("Gobi 65 " + clause)
            self.assertEqual(set(intent["preparation_restrictions"]), {"baked", "steamed"})
            self.assertEqual(screen(self.reviewed, "p03", intent).blockers, ("method_unverified:steamed",))
        for clause in ("must be baked and non-fried", "must be baked, no deep frying", "baked only"):
            intent = parse_intent("Gobi 65 " + clause)
            self.assertTrue(screen(self.reviewed, "p03", intent).eligible)
            self.assertFalse(screen(self.reviewed, "p02", intent).eligible)
        self.assertFalse(screen(self.reviewed, "p03", parse_intent("must be air-fried")).eligible)

    def test_method_and_texture_share_a_mandatory_clause(self):
        for phrase in ("baked and crispy", "crispy and baked"):
            intent = parse_intent("Gobi 65 must be " + phrase)
            self.assertEqual(intent["preparation_restrictions"], ["baked"])
            self.assertEqual(intent["mandatory_attributes"], {"crunch": "high"})
            self.assertFalse(screen(self.reviewed, "p03", intent).eligible)

    def test_mixed_refinements_with_oxford_comma_or_negative_imperative(self):
        for query in ("Dosa with rice, salt, and without egg and paneer",
                      "Dosa must contain rice and salt and must not include egg or paneer",
                      "Dosa with rice and salt, vegetarian, without egg or paneer"):
            with self.subTest(query=query):
                intent = parse_intent(query)
                self.assertEqual(intent["required_ingredients"], ["rice", "salt"])
                self.assertEqual(intent["excluded_ingredients"], ["egg", "paneer"])
                self.assertTrue(screen(self.reviewed, "p04", intent).eligible)

    def test_method_suffix_and_negations(self):
        for clause in ("must be baked only", "must not be deep fried", "must be not fried"):
            with self.subTest(clause=clause):
                intent = parse_intent("Gobi 65 " + clause)
                self.assertTrue(screen(self.reviewed, "p03", intent).eligible)
                self.assertFalse(screen(self.reviewed, "p02", intent).eligible)
        intent = parse_intent("only grilled chicken")
        self.assertEqual(intent["required_ingredients"], ["chicken"])
        self.assertEqual(intent["preparation_restrictions"], ["grilled"])
        self.assertFalse(intent["unsupported_constraints"])

    def test_mandatory_tail_after_contrast(self):
        intent = parse_intent("must be spicy but also soft")
        self.assertEqual(intent["mandatory_attributes"], {"spice": "high", "softness": "high"})
        self.assertTrue(parse_intent("must be spicy but also air fried")["unsupported_constraints"])

    def test_review_state_never_supplies_a_missing_measurement(self):
        self.assertTrue(all(p.review == "pending" for p in self.pilot.preparations.values()))
        self.assertFalse(screen(self.pilot, "p05", parse_intent("with rice")).eligible)
        self.assertTrue(screen(self.reviewed, "p05", parse_intent("with rice")).eligible)
        self.assertFalse(screen(self.reviewed, "p05", parse_intent("must be soft")).eligible)
        self.assertFalse(screen(self.reviewed, "p05", parse_intent("with rice under ₹250")).eligible)


class CompoundCoverage(SnapshotFixture):
    def setUp(self):
        super().setUp()
        self.row = self.rows[1]
        self.items = {item["id"]: item for item in self.ingredients}
        self.paste = self.items["ginger_garlic_paste"]

    def assert_incomplete(self, reason):
        with self.assertRaisesRegex(ValueError, "incomplete ingredient"):
            self.stage()
        self.row.update(coverage="partial", diet="unknown", review="accepted", decision="test only")
        catalog = self.stage()
        self.assertIn(reason, catalog.composition["p02"].unresolved)
        self.assertEqual(catalog.ingredient_status("p02", "peanut"), "unknown")
        self.assertEqual(catalog.ingredient_status("p02", "garlic"), "present")
        self.assertFalse(screen(catalog, "p02", parse_intent("without peanuts")).eligible)
        self.assertTrue(screen(catalog, "p02", parse_intent("must include garlic")).eligible)

    def test_generic_category_in_paste_even_with_separate_known_oil(self):
        self.paste["includes"].append("vegetable_oil")
        self.assert_incomplete("vegetable_oil")

    def test_nested_generic_alongside_specific_path(self):
        self.items["lemon_juice"]["includes"].append("vegetable_oil")
        self.paste["includes"].extend(("lemon_juice", "sunflower_oil"))
        self.assert_incomplete("vegetable_oil")

    def test_nested_specific_oil_preserves_membership(self):
        self.paste["includes"].extend(("coconut_oil", "sunflower_oil"))
        catalog = self.stage()
        for name in ("coconut oil", "sunflower oil", "vegetable oil"):
            self.assertEqual(catalog.ingredient_status("p02", name), "present")
        self.assertFalse(catalog.composition["p02"].unresolved)
        self.assertEqual(catalog.ingredient_status("p02", "peanut"), "absent")

    def test_unknown_additives_and_incomplete_seasonings(self):
        self.items["garam_masala"]["includes"] = ["cumin", "paste_additives"]
        self.paste["includes"].append("garam_masala")
        self.assert_incomplete("paste_additives")
        catalog = self.stage()
        self.assertIn("garam_masala", catalog.composition["p02"].unresolved)
        self.assertEqual(catalog.ingredient_status("p02", "cumin"), "present")

    def test_invalid_category_edges_and_cycle(self):
        self.paste["categories"] = ["garlic"]
        with self.assertRaisesRegex(ValueError, "category"):
            self.stage()
        self.paste.pop("categories")
        self.paste["includes"].append("lemon_juice")
        self.items["lemon_juice"]["includes"].append("ginger_garlic_paste")
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.stage()

    def test_dispute_and_unknown_path_never_support_absence(self):
        self.row.update(coverage="partial", diet="unknown", review="disputed")
        self.row["components"].append({"role": "seasoning", "items": ["garam_masala"],
                                       "source": "fried", "state": "conflicting",
                                       "kind": "curated", "locator": "test only"})
        result = screen(self.stage(), "p02", parse_intent("without egg"))
        self.assertFalse(result.eligible)
        self.assertEqual(set(result.blockers), {"disputed", "exclusion_unverified:egg"})
