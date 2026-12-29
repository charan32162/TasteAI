"""Targeted regressions for modifiers shared by the parser and recipe screen."""

import unittest
from dataclasses import replace

from tasteai.food_request import parse_intent
from tasteai.knowledge import CANDIDATE, Composition, load
from tasteai.knowledge.schema import Component, Preparation, Price
from tasteai.knowledge.screen import screen


def accepted_samples(catalog):
    """New synthetic identities and evidence, indexed by the same dish vocabulary."""
    rows, compositions = {}, {}

    def sample(key, dish, name, method, items, *, complete=True):
        rows[key] = Preparation(
            id=key, dish=dish, name=name, revision=1, form="plain", scope="Synthetic test",
            serving="fresh_without_sides", meal="breakfast", source="fixture",
            methods=(method,), methods_complete=complete, method_locator="fixture",
            components=(Component(role="base", items=items, source="fixture",
                                  state="present", kind="curated", locator="fixture"),),
            coverage="complete" if complete else "partial", diet="unknown", sensory=(),
            price=Price(kind="unknown"), review="accepted", decision="synthetic fixture only",
        )
        compositions[key] = Composition(frozenset(items), frozenset(), frozenset(), complete)

    sample("plain", "d05", "Plain Pesarattu", "griddled", ("whole_moong",))
    sample("onion", "d05", "Onion Pesarattu", "griddled", ("whole_moong", "onion"))
    sample("fried", "d06", "Punugulu", "deep_fried", ("rice", "urad"))
    sample("wells", "d07", "Gunta Ponganalu", "oiled_mould", ("dosa_batter", "carrot"), complete=False)
    sample("crepe", "d03", "Plain dosa", "griddled", ("dosa_batter",), complete=False)
    return replace(catalog, preparations=rows, composition=compositions,
                   preparation_names={"plain pesarattu": "plain", "onion pesarattu": "onion"})


class RegionalModifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load(CANDIDATE)
        cls.samples = accepted_samples(cls.catalog)

    def check(self, query, clear, accepted):
        intent = parse_intent(query, catalog=self.catalog)
        real = {k: screen(self.catalog, k, intent) for k in self.catalog.preparations}
        self.assertTrue(all(r.review == "pending" and not r.eligible for r in real.values()))
        self.assertEqual({k for k, r in real.items() if not r.blockers}, clear, query)
        self.assertEqual({k for k in self.samples.preparations if screen(self.samples, k, intent).eligible},
                         accepted, query)
        return intent

    def test_onion_exclusions_do_not_name_the_onion_variant(self):
        for query in (
            "Onion free Pesarattu", "Onion-free Pesarattu", "No onion Pesarattu",
            "Pesarattu onion free", "Pesarattu onion-free", "Pesarattu without onion",
            "Pesarattu with no onion", "Onion-free plain Pesarattu",
            "NO ONION, Pesarattu!", "Without onion. Pesarattu", "Onion-free, plain Pesarattu.",
            "Pesarattu, onion free!", "No onion plain Pesarattu", "Onion‑free Pesarattu",
            "Onion free: Pesarattu", "Pesarattu with onion-free", "Pesarattu with onion free",
        ):
            with self.subTest(query=query):
                intent = self.check(query, {"p07"}, {"plain"})
                self.assertEqual(intent["excluded_ingredients"], ["onion"])
                self.assertEqual(intent["dish_terms"], ["pesarattu"])
                self.assertEqual(intent["required_ingredients"], [])
                self.assertEqual(intent, parse_intent(query))

    def test_explicit_variant_is_independent_of_subsequent_exclusion(self):
        self.check("Plain Pesarattu", {"p07"}, {"plain"})
        self.check("Onion Pesarattu", {"p08"}, {"onion"})
        self.check("Pesarattu", {"p07", "p08"}, {"plain", "onion"})
        for query in ("Onion Pesarattu without onion", "Onion Pesarattu, onion free",
                      "No onion, Onion Pesarattu"):
            with self.subTest(query=query):
                intent = self.check(query, set(), set())
                self.assertIn("dish", screen(self.catalog, "p07", intent).blockers)
                self.assertEqual(screen(self.catalog, "p08", intent).blockers, ("ingredient_conflict:onion",))

    def test_exclusion_boundaries_preserve_other_requirements(self):
        intent = parse_intent("No onion or garlic Pesarattu with ginger under ₹100", catalog=self.catalog)
        self.assertEqual(intent["excluded_ingredients"], ["garlic", "onion"])
        self.assertEqual(intent["required_ingredients"], ["ginger"])
        self.assertEqual(intent["budget_max"], 100)
        self.assertFalse(intent["budget_max_inclusive"])
        self.assertEqual(intent["dish_terms"], ["pesarattu"])
        intent = self.check("Onion-free Pesarattu must include onion", set(), set())
        self.assertIn("ingredient", intent["contradictions"])
        self.assertEqual(parse_intent("Dosa without onion powder")["excluded_ingredients"], ["onion powder"])
        self.assertEqual(parse_intent("No rice and poha")["excluded_ingredients"], ["poha", "rice"])
        self.assertEqual(parse_intent("Dosa with no onion, poha")["excluded_ingredients"], ["onion", "poha"])

    def test_labels_in_the_reference_are_not_target_variants(self):
        intent = self.check("I love Onion Pesarattu. Give me Pesarattu without onion.", {"p07"}, {"plain"})
        self.assertEqual(intent["reference_dish"], "onion pesarattu")
        self.assertEqual(intent["excluded_ingredients"], ["onion"])

    def test_non_fried_adjectives_are_mandatory(self):
        for dish, key in (("Punugulu", "p09"), ("Gunta Ponganalu", "p10")):
            for query in (f"Non-fried {dish}", f"Non fried {dish}", f"{dish} non-fried",
                          f"{dish} must be non-fried", f"{dish}, non fried!",
                          f"Non‑fried {dish}", f"{dish} with no frying"):
                with self.subTest(query=query):
                    intent = self.check(query, set(), set())
                    self.assertEqual(intent["preparation_restrictions"], ["no_frying"])
                    self.assertEqual(intent, parse_intent(query))
                    self.assertEqual(screen(self.catalog, key, intent).blockers,
                                     ("method_unverified:no_frying",))

    def test_different_method_and_oil_constraints_remain_distinct(self):
        query = "Gunta Ponganalu with no deep frying"
        self.assertEqual(self.check(query, set(), set())["preparation_restrictions"], ["no_deep_frying"])
        self.assertTrue(self.check("Gunta Ponganalu oil-free", set(), set())["unsupported_constraints"])
        intent = self.check("Gunta Ponganalu less oily", {"p10"}, {"wells"})
        self.assertEqual(intent["attribute_targets"]["oiliness"], "low")
        self.assertEqual(intent["preparation_restrictions"], [])
        self.check("Gunta Ponganalu must be less oily", set(), set())
        self.check("Non-fried Plain Pesarattu", {"p07"}, {"plain"})
        self.assertEqual(parse_intent("Non-fried, under ₹120")["budget_max"], 120)
        intent = self.check("Gunta Ponganalu with dosa-batter, non-fried", set(), set())
        self.assertEqual(intent["preparation_restrictions"], ["no_frying"])
        self.assertFalse(intent["unsupported_constraints"])
        self.assertEqual(intent["required_ingredients"], ["dosa batter"])

    def test_compound_owns_its_original_spelling(self):
        for term in ("dosa batter", "dosa-batter", "dosa batters", "dosa-batters", "dosa‑batter"):
            for clause in (term, f"{term} and carrot", f"carrot, {term}"):
                query = f"Gunta Ponganalu with {clause}"
                with self.subTest(query=query):
                    intent = self.check(query, {"p10"}, {"wells"})
                    self.assertEqual(intent["dish_terms"], [])
                    self.assertIsNone(intent["target_dish"])
                    self.assertEqual(intent["required_ingredients"],
                                     ["dosa batter"] if clause == term else ["carrot", "dosa batter"])
                    self.assertTrue(parse_intent(query)["unsupported_constraints"])

    def test_standalone_dosa_survives_normalization(self):
        for term in ("dosa batter", "dosa-batter", "dosa batters", "dosa-batters"):
            query = f"Dosa with {term}"
            with self.subTest(query=query):
                intent = self.check(query, set(), {"crepe"})
                self.assertEqual(intent["target_dish"], "dosa")
                self.assertEqual(intent["required_ingredients"], ["dosa batter"])
                self.assertEqual(screen(self.catalog, "p10", intent).blockers, ("dish",))
                self.assertIn("required_unverified:dosa batter", screen(self.catalog, "p04", intent).blockers)
