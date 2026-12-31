"""Offline 1.3 release, cross-component and conversational regressions."""

import itertools
import json
import shutil
import tempfile
import unicodedata
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tasteai.food_request import parse_intent
from tasteai.knowledge import BATCH2, BATCH3, CANDIDATE, PILOT, _expand, _validate, load
from tasteai.knowledge.schema import Component, Preparation, Price
from tasteai.knowledge.screen import screen


def synthetic(catalog):
    """Small independent preparations with test-only decisions and no sensory data."""
    rows, composition = {}, {}
    paths = _expand(catalog.ingredients)

    def sample(key, dish, name, stages, parts, *, partial=False, uncertain=False):
        components = tuple(
            Component(role=role.lstrip("-"), items=tuple(items.split()), source="fixture",
                      state="omitted" if role.startswith("-") else "present",
                      kind="curated", locator="test")
            for role, items in parts.items()
        )
        rows[key] = Preparation(
            id=key, name=name, dish=dish, form="filled" if "filling" in parts else "plain",
            scope="Synthetic only", revision=1, source="fixture", serving="fresh_without_sides",
            meal="breakfast", methods=tuple(stages.split()), method_locator="test",
            methods_complete=not uncertain, components=components,
            coverage="partial" if partial else "complete", diet="unknown", price=Price(kind="unknown"),
            review="accepted", decision="test fixture only", sensory=(),
        )
        sources = {"fixture": SimpleNamespace(purpose="recipe", applies_to=(key,))}
        composition[key] = _validate(rows[key], catalog.ingredients, paths, sources)

    sample("plain", "d05", "Plain Pesarattu", "griddled", {"batter": "whole_moong"})
    sample("wrap", "d05", "Upma Pesarattu", "tempered griddled", {
        "batter": "whole_moong", "-batter": "onion ghee", "filling": "tomato_upma onion ghee",
        "oil": "sunflower_oil"}, partial=True)
    sample("rice", "d10", "Rice Idli", "fermented steamed", {"batter": "rice_idli_batter",
                                                            "oil": "sunflower_oil"})
    sample("cake", "d13", "Rava Idli", "tempered leavened steamed", {
        "batter": "wheat_semolina yogurt cooking_soda", "oil": "ghee", "garnish": "cashew"})
    sample("ring", "d11", "Plain Garelu", "deep_fried", {"batter": "whole_urad", "oil": "coconut_oil"})
    sample("wet", "d14", "Perugu Garelu Perugu Vada", "deep_fried water_soaked tempered yogurt_dressed",
           {"batter": "whole_urad", "oil": "frying_oil", "seasoning": "yogurt"}, partial=True)
    sample("pulp", "d15", "Tamarind Pulihora", "tempered", {
        "base": "rice tamarind_extract", "oil": "sesame_oil", "tempering": "peanut"})
    sample("zest", "d16", "Lemon Rice", "tempered", {
        "base": "rice lemon_zest", "oil": "sesame_oil", "tempering": "peanut mustard"})
    sample("fruit", "d17", "Raw Mango Pulihora", "sauteed", {
        "base": "rice raw_mango", "oil": "cooking_oil", "garnish": "peanut"}, partial=True, uncertain=True)
    aliases = {term: "wrap" for term, p in catalog.preparation_names.items() if p == "p16"}
    return replace(catalog, preparations=rows, composition=composition, preparation_names=aliases)


class BatchThreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = load(BATCH3)
        cls.samples = synthetic(cls.c)

    def parse(self, query):
        return parse_intent(query, catalog=self.c)

    def matches(self, query):
        intent = self.parse(query)
        return {key for key in self.c.preparations if not screen(self.c, key, intent).blockers}

    def test_preserved_ancestors_and_review_boundary(self):
        for folder, release, rows, ingredients, names, complete in (
            (PILOT, "1.0.0", 6, 56, 78, 4), (CANDIDATE, "1.1.0", 10, 61, 90, 6),
            (BATCH2, "1.2.0", 15, 78, 135, 7), (BATCH3, "1.3.0", 21, 89, 196, 8),
        ):
            c = load(folder)
            self.assertEqual((c.manifest.release, len(c.preparations), len(c.ingredients),
                              len(c.ingredient_names), c.summary()["complete"]),
                             (release, rows, ingredients, names, complete))
            self.assertLessEqual(c.ingredient_names.items(), self.c.ingredient_names.items())
            for key, item in c.ingredients.items():
                self.assertEqual(self.c.ingredients[key], item)
            for key, row in c.preparations.items():
                self.assertEqual(self.c.preparations[key], row)
                self.assertEqual(self.c.composition[key], c.composition[key])
                self.assertEqual((row.review, row.decision, row.price.kind), ("pending", None, "unknown"))
                self.assertEqual(len(c.inspect(key)["bands"]), 9)
                self.assertTrue(all(s.kind == "description" and s.band == "unknown"
                                    and s.review == "pending" for s in row.sensory))
        self.assertEqual(self.c.manifest.parent, "1.2.0")
        self.assertEqual(sum(p.coverage == "partial" for p in self.c.preparations.values()), 13)

    def test_immutable_concurrent_snapshots_and_rollback(self):
        def inspect(folder):
            c = load(folder)
            return (c.ingredient("curd"), len(c.variants("Idli")), len(c.variants("Pulihora")),
                    parse_intent("Must include tamarind", catalog=c)["required_ingredients"])

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(inspect, [BATCH3, PILOT, BATCH2, CANDIDATE] * 2))
        self.assertEqual(results, [("yogurt", 2, 3, ["tamarind"]), (None, 0, 0, []),
                                   (None, 1, 0, []), (None, 0, 0, [])] * 2)
        with self.assertRaises(TypeError):
            self.c.dish_queries["idli"] = ("d13",)
        self.assertEqual(load().manifest.release, "1.0.0")
        self.assertTrue(parse_intent("Must include tamarind")["unsupported_constraints"])

    def test_reject_bad_release_names_and_ancestry(self):
        with tempfile.TemporaryDirectory() as root:
            copy = shutil.copytree(BATCH3, Path(root) / "leaf")
            path = copy / "manifest.json"
            raw = path.read_text(encoding="utf-8")
            for changes in ({"parent": "1.1.0"}, {"release": "1.2.0"}, {"schema_version": "1.2"},
                            {"preparations_sha256": "0" * 64}, {"ingredient_count": 88}):
                path.write_text(json.dumps(dict(json.loads(raw), **changes)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(copy)
            for changes in ({"value": "Rava-Idli"}, {"value": "Curd"}, {"value": "Upma Pesarattu"},
                            {"extends": None}, {"dishes": ["d10", "d10"]}, {"dishes": ["d10", "d17"]}):
                data = json.loads(raw)
                data["dish_queries"][0].update(changes)
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(copy)
            parent = shutil.copytree(BATCH2, Path(root) / "parent")
            path = parent / "manifest.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["ingredients_sha256"] = "0" * 64
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch("tasteai.knowledge.BATCH2", parent), self.assertRaisesRegex(ValueError, "fingerprint"):
                load(BATCH3)
        self.assertEqual(self.matches("Rava Idli"), {"p17"})
        self.assertEqual(load(BATCH2).variants("Rava Idli"), ())

    def test_aliases_and_ordered_pairs(self):
        self.assertEqual(len(self.c.ingredient_names), 196)
        for alias, key in self.c.ingredient_names.items():
            expected = [self.c.ingredients[key].name]
            positive = self.parse(f"Must include {alias}")
            self.assertEqual(positive["required_ingredients"], expected, alias)
            self.assertFalse(positive["unsupported_constraints"], alias)
            self.assertEqual(self.parse(f"Without {alias}")["excluded_ingredients"], expected, alias)
        count = 0
        for a, b in itertools.permutations(self.c.ingredients.values(), 2):
            query = f"Must include {a.name} and {b.name} without paneer under ₹200"
            result = self.parse(query)
            self.assertEqual(result["required_ingredients"], sorted((a.name, b.name)), query)
            self.assertEqual(result["excluded_ingredients"], ["paneer"], query)
            self.assertFalse(result["unsupported_constraints"], query)
            self.assertEqual(result["budget_max"], 200)
            self.assertFalse(result["budget_max_inclusive"])
            self.assertEqual("ingredient" in result["contradictions"], "paneer" in (a.id, b.id))
            count += 1
        self.assertEqual(count, 7832)

    def test_requests_against_pending_and_independent_accepted_samples(self):
        # Each row checks a specific reason, all structurally compatible IDs
        # and the eligible set from a separate, synthetic catalog.
        cases = (
            ("Upma Pesarattu without onion", "p16", "ingredient_conflict:onion", "", ""),
            ("MLA Pesarattu without wheat", "p16", "ingredient_conflict:wheat", "", ""),
            ("Upma Pesarattu without dairy", "p16", "exclusion_unverified:dairy", "", ""),
            ("Pesarattu with Upma filling", "p16", "", "p16", "wrap"),
            ("Pesarattu without filling", "p16", "method_unverified:no_filling", "p07 p08", "plain"),
            ("Rava Idli without wheat", "p17", "ingredient_conflict:wheat", "", ""),
            ("Rava Idli without curd", "p17", "ingredient_conflict:yogurt", "", ""),
            ("Rava Idli without cashews", "p17", "ingredient_conflict:cashews", "", ""),
            ("Fermented rice Idli", "p13", "", "p13", "rice"),
            ("Idli with no frying or oil", "p17", "ingredient_conflict:oil method_unverified:no_frying", "", ""),
            ("Steamed Rava Idli", "p17", "", "p17", "cake"),
            ("Perugu Garelu without dairy", "p18", "ingredient_conflict:dairy", "", ""),
            ("Non-fried Perugu Garelu", "p18", "method_unverified:no_frying", "", ""),
            ("Perugu Garelu without tempering", "p18", "method_unverified:no_tempering", "", ""),
            ("Plain Garelu with no curd", "p14", "", "p14", "ring"),
            ("Soft Garelu without deep frying", "p18", "method_unverified:no_deep_frying", "", ""),
            ("Pulihora without tamarind", "p19", "ingredient_conflict:tamarind", "p20", "zest"),
            ("Tamarind Pulihora without peanuts", "p19", "ingredient_conflict:peanuts", "", ""),
            ("Lemon Rice without peanuts or cashews", "p20", "ingredient_conflict:peanuts", "", ""),
            ("Lemon Rice without mustard", "p20", "ingredient_conflict:mustard", "", ""),
            ("Raw Mango Pulihora without sesame", "p21", "exclusion_unverified:sesame", "", ""),
            ("Mango Rice without tamarind", "p21", "exclusion_unverified:tamarind", "", ""),
            ("Pulihora with no frying or peanuts", "p19",
             "ingredient_conflict:peanuts method_unverified:no_frying", "", ""),
            ("Lemon Rice under ₹100", "p20", "price_unverified", "", ""),
            ("Something tangy without tamarind", "p20",
             "", "p02 p04 p05 p06 p07 p08 p14 p20", "plain rice cake ring zest"),
            ("Something similar to Pulihora without peanuts", "p20",
             "clarification_required ingredient_conflict:peanuts", "", ""),
        )
        self.assertEqual(len(cases), 26)
        for query, key, reason, compatible, accepted in cases:
            with self.subTest(query=query):
                intent = self.parse(query)
                real = {k: screen(self.c, k, intent) for k in self.c.preparations}
                self.assertTrue(all(r.review == "pending" and not r.eligible for r in real.values()))
                self.assertEqual(real[key].blockers, tuple(reason.split()))
                self.assertEqual({k for k, r in real.items() if not r.blockers}, set(compatible.split()))
                self.assertEqual({k for k in self.samples.preparations if screen(self.samples, k, intent).eligible},
                                 set(accepted.split()))

    def test_multilingual_scopes_and_specific_names(self):
        for term, keys in {
            "Idli": {"p13", "p17"}, "ఇడ్లీ": {"p13", "p17"}, "Plain Idli": {"p13"},
            "Garelu": {"p14", "p18"}, "గారెలు": {"p14", "p18"}, "Plain Garelu": {"p14"},
            "Pulihora": {"p19", "p20", "p21"}, "పులిహోర": {"p19", "p20", "p21"},
            "Pesarattu": {"p07", "p08", "p16"}, "Plain Pesarattu": {"p07"}, "Onion Pesarattu": {"p08"},
        }.items():
            self.assertEqual({p.id for p in self.c.variants(term)}, keys)
            self.assertEqual(self.matches(term), keys, term)
        self.assertEqual(self.matches("Vada"), {"p14", "p15", "p18"})
        for key in ("p16", "p17", "p18", "p19", "p20", "p21"):
            row = self.c.preparations[key]
            dish = next(d for d in self.c.manifest.dishes if d.id == row.dish)
            identity = row if key == "p16" else dish
            for term in (identity.name, *(a.value for a in identity.aliases)):
                query = unicodedata.normalize("NFD", term.upper().replace(" ", "-")) + "!"
                self.assertEqual([p.id for p in self.c.variants(query)], [key], term)
                self.assertEqual(self.matches(query), {key}, query)
        for query in ("Dahi Vada", "Instant Idli", "Millet Idli", "Lemon Rice or Mango Rice",
                      "Rava Idli and Perugu Vada", "Upma Pesarattu and Onion Pesarattu"):
            self.assertFalse(self.matches(query), query)

    def test_shell_and_filling_are_independent(self):
        for item in ("wheat", "wheat semolina", "tomato", "ginger", "onion", "mustard", "upma filling"):
            self.assertEqual(self.c.ingredient_status("p16", item), "present", item)
        for item in ("ghee", "peanuts", "cashew", "coriander", "turmeric"):
            self.assertEqual(self.c.ingredient_status("p16", item), "unknown", item)
        self.assertIn("cooking_oil", self.samples.composition["wrap"].unresolved)
        for item in ("onion", "dairy", "wheat"):
            # The test shell omits onion and ghee. Its filling contains both.
            self.assertEqual(self.samples.ingredient_status("wrap", item), "present")
            self.assertFalse(screen(self.samples, "wrap", self.parse("Pesarattu without " + item)).eligible)
        self.assertEqual(self.matches("Pesarattu with filling"), {"p16"})
        self.assertFalse(self.parse("Pesarattu with Upma filling")["filling"])
        self.assertFalse(self.matches("ఉప్మా పెసరట్టు without wheat or onion"))
        self.assertEqual(self.matches("Without filling Pesarattu"), {"p07", "p08"})
        self.assertIn("preparation", self.parse("Pesarattu must be filled, without filling")["contradictions"])

    def test_instant_steaming_and_frying_history(self):
        for item in ("rice", "rice rava", "idli rava", "rice flour", "wheat flour", "rice idli batter"):
            self.assertFalse(self.matches("Rava Idli must include " + item), item)
        self.assertEqual(self.matches("Rava Idli must include curd and baking soda"), {"p17"})
        self.assertEqual(self.matches("Idli must be non-fermented"), {"p17"})
        self.assertEqual(self.matches("Idli must be leavened and steamed"), {"p17"})
        self.assertFalse(self.matches("Rava Idli only steamed"))
        self.assertFalse(self.matches("Rava Idli must be fermented"))
        self.assertFalse(self.matches("రవ్వ ఇడ్లీ without పెరుగు"))
        self.assertFalse(self.matches("Rava Idli, no frying or oil"))
        self.assertEqual(self.matches("Perugu Vada must be deep fried"), {"p18"})
        self.assertFalse(self.matches("పెరుగు గారెలు without deep frying"))
        self.assertEqual(self.matches("Garelu with whole urad and split urad"), {"p18"})
        self.assertEqual(self.c.ingredient_status("p18", "coconut oil"), "unknown")
        self.assertEqual(self.c.ingredient_status("p14", "coconut oil"), "present")
        self.assertEqual(self.c.ingredient_status("p18", "frying oil"), "present")
        self.assertLess(self.c.preparations["p18"].methods.index("deep_fried"),
                        self.c.preparations["p18"].methods.index("water_soaked"))

    def test_rice_ingredients_oils_and_unknown_stages(self):
        self.assertEqual(self.matches("Pulihora with tamarind"), {"p19"})
        self.assertEqual(self.matches("Pulihora with lemon zest and lemon juice"), {"p20"})
        self.assertEqual(self.matches("Pulihora with raw mango and cashews"), {"p21"})
        self.assertEqual(self.matches("Pulihora with sesame oil"), {"p19", "p20"})
        self.assertFalse(self.matches("Pulihora must include sesame seeds"))
        self.assertFalse(self.matches("Pulihora without sesame"))
        self.assertEqual(self.matches("Vegan Pulihora"), {"p20"})
        self.assertEqual(self.matches("Pulihora without deep frying"), {"p19", "p20"})
        self.assertFalse(self.c.preparations["p21"].methods_complete)
        for negative in ("no frying", "no deep frying", "no tempering", "no fermentation"):
            intent = self.parse("Mango Rice with " + negative)
            self.assertFalse(screen(self.samples, "fruit", intent).eligible, negative)
        self.assertEqual(self.c.composition["p19"].unresolved, {"asafoetida", "jaggery"})
        self.assertEqual(self.c.ingredient_status("p20", "green chilli"), "unknown")
        self.assertEqual(self.c.ingredient_status("p20", "cashew"), "absent")
        self.assertEqual(self.c.ingredient_status("p21", "sesame oil"), "unknown")
        self.assertEqual(self.c.ingredient_status("p21", "mustard seeds"), "present")

    def test_combined_negation_contradictions_and_unsupported_requirements(self):
        for phrase in ("no tamarind or cashews", "without cashews and tamarind",
                       "without cashew nuts, tamarind"):
            self.assertEqual(self.matches("Nimmakaya Pulihora " + phrase), {"p20"})
        self.assertFalse(self.matches("No wheat Rava Idli"))
        self.assertFalse(self.matches("నిమ్మకాయ పులిహోర without ఆవాలు"))
        self.assertFalse(self.matches("Lemon Rice with mustard without mustard seeds"))
        self.assertFalse(self.matches("Perugu Vada must be tempered without tempering"))
        self.assertFalse(self.matches("Pesarattu must include wheat and mystery powder"))
        for query in ("Garelu must be soft", "Pulihora must be tangy", "Lemon Rice must be crunchy",
                      "Upma Pesarattu must be crispy", "Perugu Vada must be air fried"):
            self.assertFalse(self.matches(query), query)
        for word, inclusive in (("under", False), ("within", True)):
            intent = self.parse(f"Lemon Rice {word} ₹100")
            self.assertEqual((intent["budget_max"], intent["budget_max_inclusive"]), (100, inclusive))
            self.assertEqual(screen(self.samples, "zest", intent).blockers, ("price_unverified",))
        intent = self.parse("Something similar to Pulihora without peanuts")
        self.assertEqual(intent["reference_dish"], "pulihora")
        self.assertEqual(intent["excluded_ingredients"], ["peanuts"])
        self.assertIn("reference comparison unavailable", intent["unsupported_constraints"])
