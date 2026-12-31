"""Cumulative dum snapshot and offline, evidence-bound screening."""

import itertools
import json
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import get_args

from tasteai.food_request import parse_intent
from tasteai.knowledge import BATCH2, BATCH3, BATCH4, CANDIDATE, PILOT, _expand, _validate, load
from tasteai.knowledge.schema import Component, Method, Preparation, Price
from tasteai.knowledge.screen import _FRYING, _OTHER_STAGES, screen


def synthetic(catalog):
    """Independent, deliberately small accepted samples. Never edit a source record."""
    rows, compositions = {}, {}
    paths = _expand(catalog.ingredients)

    def sample(key, dish, stages, parts, diet="non_vegetarian"):
        components = tuple(
            Component(role=role, items=tuple(items.split()), source="fixture", locator="test",
                      state="present", kind="curated")
            for role, items in dict(base="basmati_rice", finish="mint coriander saffron", **parts).items()
        )
        row = Preparation(
            id=key, dish=dish, name=f"Synthetic {key} biryani", revision=1, form="layered",
            serving="fresh_without_sides", meal="main_course", scope="test", source="fixture",
            method_locator="test", methods=tuple(stages.split()) + ("layered", "dum_cooked", "rested"),
            methods_complete=True, components=components, diet=diet,
            coverage="complete" if diet == "vegetarian" else "partial",
            price=Price(kind="unknown"), sensory=(), review="accepted", decision="test only",
        )
        sources = {"fixture": SimpleNamespace(purpose="recipe", applies_to=(key,))}
        compositions[key] = _validate(row, catalog.ingredients, paths, sources)
        rows[key] = row

    sample("bird", "d18", "fried_unspecified marinated parboiled",
           dict(oil="frying_oil", marinade="chicken yogurt ghee ginger_garlic_paste fried_onion garam_masala"))
    sample("veg", "d19", "parboiled sauteed", dict(oil="ghee", gravy="onion carrot cashew almond yogurt"),
           "vegetarian")
    sample("eggs", "d20", "boiled pan_fried", dict(oil="ghee", gravy="egg yogurt fried_onion garam_masala",
                                                  egg_fry="egg ghee"))
    return replace(catalog, preparations=rows, composition=compositions)


class BatchFourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = load(BATCH4)
        cls.samples = synthetic(cls.c)

    def parse(self, query):
        return parse_intent(query, catalog=self.c)

    def matches(self, query):
        intent = self.parse(query)
        return {k for k in self.c.preparations if not screen(self.c, k, intent).blockers}

    def test_requests_on_pending_and_independent_samples(self):
        # Structural set across the entire release, plus a representative reason for rejection.
        cases = (
            ("Vegetarian biryani", "p23", "p24", "diet_conflict"),
            ("Vegan biryani", "", "p23", "diet_conflict"),
            ("Egg-free biryani", "p23", "p22", "exclusion_unverified:egg"),
            ("Chicken biryani without chicken", "", "p22", "ingredient_conflict:chicken"),
            ("Egg biryani without eggs", "", "p24", "ingredient_conflict:egg"),
            ("Vegetable biryani without paneer", "p23", "p24", "dish"),
            ("Vegetarian biryani without egg", "p23", "p24", "ingredient_conflict:egg"),
            ("Biryani without dairy", "", "p23", "ingredient_conflict:dairy"),
            ("Biryani without curd or ghee", "", "p22", "ingredient_conflict:yogurt"),
            ("Biryani without fried onions", "p23", "p22", "ingredient_conflict:fried onion"),
            ("Onion-free biryani", "", "p23", "ingredient_conflict:onion"),
            ("Biryani without cashews or almonds", "", "p23", "ingredient_conflict:almonds"),
            ("Biryani without ginger-garlic paste", "p23", "p24", "exclusion_unverified:ginger-garlic paste"),
            ("Biryani must contain basmati rice", "p22 p23 p24", "", ""),
            ("Biryani must contain mint and coriander", "p22 p23 p24", "", ""),
            ("Biryani without saffron", "", "p22", "ingredient_conflict:saffron"),
            ("Biryani without commercial masala", "", "p23", "exclusion_unverified:commercial masala"),
            ("Biryani cooked in coconut oil", "", "p22", "clarification_required"),
            ("Non-fried biryani", "", "p23", "method_unverified:no_frying"),
            ("Biryani without deep frying", "p23 p24", "p22", "method_unverified:no_deep_frying"),
            ("Dum-cooked biryani", "p22 p23 p24", "", ""),
            ("Biryani without marination", "p23 p24", "p22", "method_unverified:no_marination"),
            ("Biryani with no frying or ghee", "", "p24", "ingredient_conflict:ghee"),
            ("Oil-free dum biryani", "", "p23", "clarification_required"),
            ("Egg biryani with boiled eggs only", "", "p24", "clarification_required"),
            ("Biryani must be less oily", "", "p23", "clarification_required"),
            ("Chicken Dum Biryani", "p22", "p24", "dish"),
            ("Vegetable Dum Biryani", "p23", "p22", "dish"),
            ("Egg Dum Biryani", "p24", "p22", "dish"),
            ("Hyderabadi biriyani", "p22 p23 p24", "", ""),
            ("Biryani without meat or eggs", "p23", "p22", "ingredient_conflict:meat"),
            ("Vegetarian alternative to Chicken Biryani", "", "p23", "clarification_required"),
            ("Something similar to Chicken Biryani without paneer", "", "p23", "clarification_required"),
            ("Biryani under ₹200", "", "p23", "price_unverified"),
            ("Biryani within ₹200", "", "p23", "price_unverified"),
            ("Biryani with an unknown ingredient", "", "p23", "clarification_required"),
        )
        self.assertEqual(len(cases), 36)
        sample_ids = {"p22": "bird", "p23": "veg", "p24": "eggs"}
        for query, expected, key, reason in cases:
            with self.subTest(query=query):
                intent = self.parse(query)
                results = {k: screen(self.c, k, intent) for k in self.c.preparations}
                self.assertFalse(any(r.eligible for r in results.values()))
                self.assertEqual({k for k, r in results.items() if not r.blockers}, set(expected.split()))
                if key:
                    self.assertIn(reason, results[key].blockers)
                eligible = {k for k in self.samples.preparations if screen(self.samples, k, intent).eligible}
                self.assertEqual(eligible, {sample_ids[k] for k in expected.split()})

    def test_aliases_and_ordered_pairs(self):
        self.assertEqual(len(self.c.ingredient_names), 249)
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
        self.assertEqual(count, 12210)

    def test_snapshot_and_rollback(self):
        c = self.c
        self.assertEqual(c.summary(), dict(release="1.4.0", families=13, dishes=20, preparations=24,
                                           ingredients=111, complete=9, disputed=0, accepted=0,
                                           descriptions=26, assessed=0))
        self.assertEqual(c.manifest.parent, "1.3.0")
        self.assertEqual(sum(p.coverage == "partial" for p in c.preparations.values()), 15)
        for key, p in c.preparations.items():
            self.assertEqual((p.review, p.decision, p.price.kind), ("pending", None, "unknown"))
            self.assertEqual(len(c.inspect(key)["bands"]), 9)
        previous = load(BATCH3)
        for attr in ("preparations", "composition", "ingredients", "ingredient_names", "dish_queries"):
            self.assertLessEqual(getattr(previous, attr).items(), getattr(c, attr).items())

    def test_concurrent_vocabulary_isolation(self):
        def inspect(folder):
            c = load(folder)
            terms = parse_intent("Must include saffron", catalog=c)["required_ingredients"]
            return len(c.ingredient_names), terms, len(c.variants("బిర్యానీ"))

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(inspect, [BATCH4, PILOT, BATCH3, CANDIDATE, BATCH2] * 2))
        self.assertEqual(results, [(249, ["saffron"], 3), (78, [], 0), (196, [], 0),
                                   (90, [], 0), (135, [], 0)] * 2)
        self.assertEqual(load().manifest.release, "1.0.0")
        self.assertTrue(parse_intent("Must include saffron")["unsupported_constraints"])

    def test_bad_branch_cannot_corrupt_loaded_catalog(self):
        with tempfile.TemporaryDirectory() as root:
            leaf = shutil.copytree(BATCH4, Path(root) / "copy")
            path = leaf / "manifest.json"
            original = path.read_text(encoding="utf-8")
            for change in ({"parent": "1.2.0"}, {"preparations_sha256": "0" * 64},
                           {"ingredients_sha256": "1" * 64}, {"release": "1.3.0"},
                           {"dishes": [*json.loads(original)["dishes"], self.c.manifest.dishes[0].model_dump()]}):
                path.write_text(json.dumps(dict(json.loads(original), **change)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(leaf)
            for alias in ("Pulihora", "curd", "Rava-Idli", "పులిహోర"):
                data = json.loads(original)
                data["dish_queries"][0]["value"] = alias
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(leaf)
        self.assertEqual(self.matches("Egg dum biryani"), {"p24"})
        self.assertIsNone(load(BATCH3).ingredient("saffron"))

    def test_terms_and_spelling(self):
        for dish in self.c.manifest.dishes[-3:]:
            for term in (dish.name, *(a.value for a in dish.aliases)):
                self.assertEqual(self.matches(term), {p.id for p in self.c.variants(dish.name)}, term)
        for q in self.c.manifest.dish_queries:
            if "d18" in q.dishes:
                self.assertEqual(self.matches(q.value), {"p22", "p23", "p24"}, q.value)
        for query in ("Pulao", "Pulao or biryani", "Pakki chicken biryani", "Egg or chicken biryani",
                      "Anda biryani without egg", "Chicken biriyani, vegetarian only"):
            self.assertFalse(self.matches(query), query)

    def test_layer_components_and_derivatives(self):
        c = self.c
        for key in ("p22", "p23", "p24"):
            for ingredient in ("rice", "ginger", "garlic", "onion", "mint", "saffron", "dairy", "milk"):
                self.assertEqual(c.ingredient_status(key, ingredient), "present", (key, ingredient))
            self.assertFalse(c.has_ingredient(key, "rice flour"))
            self.assertEqual(c.has_ingredient(key, "milk"), key != "p22")
            self.assertEqual(c.has_ingredient(key, "fried onions"), key != "p23")
            self.assertEqual(c.has_ingredient(key, "garam masala"), key != "p23")
            self.assertFalse(c.has_ingredient(key, "biryani masala"))
            self.assertEqual(c.ingredient_status(key, "paneer"), "absent" if key == "p23" else "unknown")
        self.assertEqual(self.matches("Biryani with fried-onions"), {"p22", "p24"})
        self.assertEqual(self.matches("Biryani with roasted cumin powder"), {"p22"})
        self.assertEqual(self.matches("Biryani with mint leaves and cilantro"), {"p22", "p23", "p24"})
        self.assertEqual(self.matches("Biryani with saffron milk"), {"p23", "p24"})
        self.assertEqual(self.matches("Biryani with saffron water"), {"p22"})
        self.assertEqual(self.parse("Dosa with biryani masala")["dish_terms"], ["dosa"])

    def test_stage_specific_fats_and_incomplete_blends(self):
        c = self.c
        for key, role, medium in (("p22", "onion_fry", "frying_oil"), ("p23", "gravy", "ghee"),
                                  ("p24", "onion_fry", "ghee"), ("p24", "egg_fry", "ghee")):
            self.assertTrue(any(x.role == role and medium in x.items and x.state == "present"
                                for x in c.preparations[key].components))
        for key in ("p22", "p24"):
            self.assertIn("garam_masala", c.composition[key].unresolved)
            self.assertEqual(c.ingredient_status(key, "peanut oil"), "unknown")
        self.assertIn("paste_additives", c.composition["p22"].unresolved)
        self.assertEqual(c.ingredient_status("p22", "fried onion"), "present")
        for query in ("Biryani fried in coconut oil", "Biryani cooked using ghee",
                      "Biryani with coconut oil for frying"):
            self.assertIn("unverified cooking medium", self.parse(query)["unsupported_constraints"])

    def test_stage_scope_and_early_frying(self):
        self.assertEqual(set(get_args(Method)), _FRYING | _OTHER_STAGES)
        for query in ("Biryani must be steamed", "Biryani must be roasted", "Biryani must be deep fried",
                      "Egg biryani only boiled", "Boiled eggs only, egg biryani", "Egg biryani boiled eggs only",
                      "Biryani must be spicy", "Biryani must be aromatic", "Marinated biryani without marination"):
            self.assertFalse(self.matches(query), query)
        for query, expected in (("Biryani must be dum cooked", {"p22", "p23", "p24"}),
                                ("Biryani must be parboiled", {"p22", "p23"}),
                                ("Biryani must be boiled", {"p24"}),
                                ("Biryani must be fried", {"p22", "p24"}),
                                ("Biryani must be marinated", {"p22"}),
                                ("Unmarinated biryani", {"p23", "p24"})):
            self.assertEqual(self.matches(query), expected, query)

    def test_incomplete_or_invalid_history(self):
        samples = self.samples
        veg = samples.preparations["veg"]
        for data in ({"methods_complete": False}, {"methods": (*veg.methods, "unknown_stage")}):
            changed = replace(samples, preparations={"veg": veg.model_copy(update=data)})
            for query in ("Biryani without deep frying", "Biryani without marination", "Dum-cooked biryani"):
                self.assertFalse(screen(changed, "veg", self.parse(query)).eligible, query)
        for stages in (("layered", "rested"), ("dum_cooked", "layered", "rested")):
            with self.assertRaisesRegex(ValueError, "invalid layered dum history"):
                _validate(veg.model_copy(update={"methods": stages}), samples.ingredients,
                          _expand(samples.ingredients), {"fixture": SimpleNamespace(purpose="recipe",
                                                                                  applies_to=("veg",))})

    def test_mixed_clauses_prices_and_comparisons(self):
        for query in ("Egg free biriyani, no fried onions", "No fried onions biryani", "Eggless biryani",
                      "Biryani without birista, vegetarian only", "Without marination biryani, no eggs"):
            self.assertEqual(self.matches(query), {"p23"}, query)
        for marker, inclusive in (("under", False), ("within", True)):
            intent = self.parse(f"Vegetable dum biryani {marker} ₹200 excluding paneer")
            self.assertEqual((intent["budget_max"], intent["budget_max_inclusive"]), (200, inclusive))
            self.assertEqual(intent["excluded_ingredients"], ["paneer"])
        intent = self.parse("Vegetarian alternative to Chicken Biryani without paneer while keeping aroma")
        self.assertEqual(intent["reference_dish"], "chicken biryani")
        self.assertEqual(intent["required_ingredients"], [])
        self.assertEqual(intent["excluded_ingredients"], ["paneer"])
        self.assertIn("reference comparison unavailable", intent["unsupported_constraints"])
