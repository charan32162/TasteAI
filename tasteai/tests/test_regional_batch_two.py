"""Offline 1.2 regression coverage. No genuine review or price changes."""

import hashlib
import itertools
import json
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tasteai.food_request import parse_intent
from tasteai.knowledge import BATCH2, CANDIDATE, PILOT, Composition, load
from tasteai.knowledge.schema import Component, Preparation, Price
from tasteai.knowledge.screen import screen


def synthetic(catalog):
    """Independent test records using the same search vocabulary."""
    rows, compositions = {}, {}

    def sample(key, dish, name, items, stages, *, complete=True, methods_complete=True):
        keys = tuple(items.split())
        rows[key] = Preparation(
            id=key, name=name, dish=dish, form="plain", scope="Synthetic test only",
            revision=1, source="fixture", serving="fresh_without_sides", meal="breakfast",
            methods=tuple(stages.split()), method_locator="fixture", methods_complete=methods_complete,
            components=(Component(role="base", items=keys, source="fixture", state="present",
                                  kind="curated", locator="fixture"),),
            coverage="complete" if complete else "partial", diet="vegan" if complete else "unknown",
            price=Price(kind="unknown"), review="accepted", decision="synthetic fixture only", sensory=(),
        )
        compositions[key] = Composition(frozenset(keys), frozenset(), frozenset({"plant"}), complete)

    sample("sheet", "d08", "Sarva Pindi", "rice rice_flour sesame peanut onion vegetable_oil sunflower_oil", "ground pan_cooked")
    sample("bean", "d09", "Pesara Punukulu", "whole_moong green_gram vegetable_oil sunflower_oil", "soaked ground deep_fried")
    sample("cake", "d10", "Rice Idli", "rice urad cooking_oil", "soaked ground fermented steamed",
           complete=False)
    sample("ring", "d11", "Garelu Medu Vada", "whole_urad urad vegetable_oil sunflower_oil", "soaked ground deep_fried")
    sample("patty", "d12", "Masala Vada", "chana_dal onion", "ground deep_fried", complete=False)
    sample("mixed", "d10", "Mixed idli", "rice coconut_oil vegetable_oil", "steamed tempered")
    sample("partial", "d10", "Partial idli", "rice", "steamed", complete=False, methods_complete=False)
    return replace(catalog, preparations=rows, composition=compositions, preparation_names={})


class BatchTwoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = load(BATCH2)
        cls.samples = synthetic(cls.c)

    def parse(self, query):
        return parse_intent(query, catalog=self.c)

    def check(self, query, key, blockers, eligible):
        intent = self.parse(query)
        real = {k: screen(self.c, k, intent) for k in self.c.preparations}
        self.assertTrue(all(r.review == "pending" and not r.eligible for r in real.values()))
        self.assertEqual(real[key].blockers, blockers, query)
        self.assertEqual({k for k in self.samples.preparations if screen(self.samples, k, intent).eligible},
                         eligible, query)
        return intent

    def test_snapshot_chain_and_review_evidence(self):
        for c, release, size, names, rows, complete in (
            (load(), "1.0.0", 56, 78, 6, 4),
            (load(CANDIDATE), "1.1.0", 61, 90, 10, 6),
            (self.c, "1.2.0", 78, 135, 15, 7),
        ):
            self.assertEqual((c.manifest.release, len(c.ingredients), len(c.ingredient_names),
                              len(c.preparations), c.summary()["complete"]),
                             (release, size, names, rows, complete))
            self.assertEqual(c.summary()["accepted"], 0)
            self.assertEqual(c.summary()["assessed"], 0)
            for key, row in c.preparations.items():
                self.assertEqual(self.c.preparations[key], row)
                self.assertEqual(self.c.composition[key], c.composition[key])
                self.assertEqual(row.review, "pending")
                self.assertIsNone(row.decision)
                self.assertEqual(row.price.kind, "unknown")
                self.assertEqual(len(c.inspect(key)["bands"]), 9)
                self.assertTrue(all(s.band == "unknown" and s.review == "pending" for s in row.sensory))
        self.assertEqual(self.c.manifest.parent, "1.1.0")
        self.assertEqual(self.c.preparations["p14"].diet, "vegan")
        for key in ("p11", "p12", "p13", "p15"):
            self.assertEqual(self.c.preparations[key].diet, "unknown")

    def test_aliases_and_ordered_pairs(self):
        for alias, key in self.c.ingredient_names.items():
            positive = self.parse(f"Must include {alias}")
            self.assertEqual(positive["required_ingredients"], [self.c.ingredients[key].name], alias)
            self.assertFalse(positive["unsupported_constraints"], alias)
            self.assertEqual(self.parse(f"Without {alias}")["excluded_ingredients"],
                             [self.c.ingredients[key].name], alias)
        count = 0
        for a, b in itertools.permutations(self.c.ingredients.values(), 2):
            query = f"Must include {a.name} and {b.name} without paneer under ₹200"
            result = self.parse(query)
            self.assertEqual(result["required_ingredients"], sorted((a.name, b.name)), query)
            self.assertEqual(result["excluded_ingredients"], ["paneer"], query)
            self.assertEqual(result["budget_max"], 200)
            self.assertFalse(result["budget_max_inclusive"])
            self.assertFalse(result["unsupported_constraints"], query)
            self.assertEqual("ingredient" in result["contradictions"], "paneer" in (a.id, b.id))
            count += 1
        self.assertEqual(count, 6006)

    def test_dish_names_and_competing_aliases(self):
        for name, dish in self.c.dish_names.items():
            expected = {p.id for p in self.c.preparations.values() if p.dish == dish}
            self.assertEqual({p.id for p in self.c.variants(name)}, expected)
            if dish in {"d08", "d09", "d10", "d11", "d12", "d06"}:
                intent = self.parse(name.upper().replace(" ", "-") + "!")
                self.assertEqual(intent["target_dish"], name)
                self.assertFalse(intent["ambiguous"])
                self.assertEqual({k for k in self.c.preparations if not screen(self.c, k, intent).blockers},
                                 expected, name)
        for query in ("Punukulu and Pesara Punukulu", "గారెలు and Masala Vada",
                      "Rava idli", "Wheat idli", "Perugu Garelu", "Instant idly"):
            self.assertFalse(any(not screen(self.c, k, self.parse(query)).blockers
                                 for k in self.c.preparations), query)

    def test_sheet_and_bean_fritters(self):
        self.check("Sarva Pindi without peanuts", "p11", ("ingredient_conflict:peanuts",), set())
        self.check("Sarva Pindi without sesame", "p11", ("ingredient_conflict:sesame",), set())
        self.check("Sarva Pindi must contain rice flour", "p11", (), {"sheet"})
        self.check("సర్వపిండి with బియ్యప్పిండి", "p11", (), {"sheet"})
        self.check("Sarvapindi without నువ్వులు", "p11", ("ingredient_conflict:sesame",), set())
        self.check("Pesara Punukulu with whole green gram", "p12", (), {"bean"})
        self.check("Pesara Punukulu without urad dal", "p12", ("exclusion_unverified:urad dal",), {"bean"})
        self.check("Non-fried Pesara Punukulu", "p12", ("method_unverified:no_frying",), set())
        self.check("పెసర పునుగులు with పెసలు", "p12", (), {"bean"})
        self.check("Pesara Punukulu with split moong", "p12", ("required_unverified:split moong",), set())

    def test_rice_cake_and_mould_oil(self):
        self.check("Steamed rice idli", "p13", (), {"cake", "mixed"})
        self.check("Rice idli without oil", "p13", ("ingredient_conflict:oil",), set())
        self.check("Idli must be fermented", "p13", (), {"cake"})
        self.check("Idli without rice", "p13", ("ingredient_conflict:rice",), set())
        self.check("Idli steamed only", "p13", (), {"cake"})
        self.check("Idli must be soft", "p13", ("attribute_unverified:softness",), set())
        self.check("Oil-free Idli", "p13", ("clarification_required",), set())
        self.assertTrue(self.parse("Idli must be air fried")["unsupported_constraints"])
        self.assertTrue(self.parse("Unfermented idli")["unsupported_constraints"])
        self.assertTrue(parse_intent("Idli must be fermented")["unsupported_constraints"])
        self.assertEqual(self.parse("ఇడ్లీ must be fermented and steamed")["preparation_restrictions"],
                         ["fermented", "steamed"])

    def test_rings_and_patties(self):
        for query in ("Garelu without onion", "Onion-free Garelu", "Garelu, onion free!",
                      "No onion, Minapa Garelu", "మినప గారెలు with no onion", "Medu Vada without onion"):
            self.check(query, "p14", (), {"ring"})
        self.check("Non-fried Garelu", "p14", ("method_unverified:no_frying",), set())
        self.check("Masala Vada with chana dal", "p15", (), {"patty"})
        self.check("మసాలా వడలు with శనగపప్పు", "p15", (), {"patty"})
        self.check("Masala Vada without onion", "p15", ("ingredient_conflict:onion",), set())
        self.check("Vada without peanuts", "p14", (), {"ring"})
        self.assertIn("exclusion_unverified:peanuts",
                      screen(self.c, "p15", self.parse("Vada without peanuts")).blockers)
        self.check("Onion-free Masala Vada must contain onion", "p15",
                   ("clarification_required", "ingredient_conflict:onion"), set())

    def test_advisory_taste_pricing_and_method_coverage(self):
        intent = self.check("Vegetarian breakfast under ₹150", "p14", ("price_unverified",), set())
        self.assertFalse(intent["budget_max_inclusive"])
        self.assertTrue(self.parse("Vegetarian breakfast within ₹150")["budget_max_inclusive"])
        request = self.parse("Something crispy without deep frying")
        self.assertEqual(request["attribute_targets"]["crunch"], "high")
        self.assertFalse(request["mandatory_attributes"])
        self.assertEqual(request["preparation_restrictions"], ["no_deep_frying"])
        self.assertEqual({k for k in self.c.preparations if k >= "p11" and
                          not screen(self.c, k, request).blockers}, {"p11", "p13"})
        self.check("Sarva Pindi with no frying", "p11", ("method_unverified:no_frying",), set())
        self.check("Garelu must be crispy", "p14", ("attribute_unverified:crunch",), set())
        self.assertEqual(self.parse("Garelu less oily")["attribute_targets"]["oiliness"], "low")
        self.assertTrue(self.parse("Garelu must be less oily")["unsupported_constraints"])
        for query in ("Idli must be fermented", "Idli must be steamed", "Idli with no frying",
                      "Idli with no deep frying"):
            self.assertFalse(screen(self.samples, "partial", self.parse(query)).eligible, query)

    def test_forms_compounds_and_unknowns(self):
        for key, present, unknown, absent in (
            ("p11", ("rice", "rice flour", "peanut", "sesame"), ("peanut oil", "sesame oil"), ()),
            ("p12", ("whole moong", "green gram", "oil"), ("split moong", "ginger", "urad flour"), ()),
            ("p13", ("rice", "rice idli batter", "whole urad", "urad", "oil"), ("idli rava", "ghee"), ()),
            ("p14", ("whole urad", "coconut oil", "oil", "frying oil"), (),
             ("onion", "split urad dal", "urad flour", "sunflower oil", "peanut", "sesame oil")),
            ("p15", ("chickpeas", "chana dal", "garlic", "ginger", "coconut oil"), ("gram flour",), ()),
        ):
            for state, terms in (("present", present), ("unknown", unknown), ("absent", absent)):
                for term in terms:
                    self.assertEqual(self.c.ingredient_status(key, term), state, (key, term))
        self.assertEqual(self.c.ingredient_status("p04", "whole urad"), "unknown")
        for term in ("idli rava", "rice-idli-batter", "idli rice"):
            intent = self.parse(f"Garelu with {term}")
            self.assertFalse(intent["dish_terms"])
            self.assertNotIn("dish", screen(self.c, "p14", intent).blockers)
        self.assertIn("ingredient", self.parse("Idli with whole urad without whole urad dal")["contradictions"])
        self.assertTrue(self.parse("Garelu must contain mystery paste")["unsupported_constraints"])

    def test_specific_target_survives_compounds_and_references(self):
        for query, target in (
            ("Masala Vada with chana dal", "masala vada"),
            ("Garelu with idli rava", "garelu"),
            ("I love Punugulu. Give me Pesara Punukulu without onion.", "pesara punukulu"),
            ("Steamed rice idli with idli rice", "rice idli"),
            ("Gunta Ponganalu with dosa-batter", "gunta ponganalu"),
            ("Onion Pesarattu without onion", "onion pesarattu"),
        ):
            self.assertEqual(self.parse(query)["target_dish"], target, query)
        self.assertEqual(parse_intent("Masala Vada")["target_dish"], "vada")
        self.assertIsNone(parse_intent("Gunta Ponganalu", catalog=load(CANDIDATE))["target_dish"])

    def test_shared_negation_keeps_both_method_and_ingredients(self):
        for query, key, method, excluded in (
            ("Sarva Pindi without deep frying or peanuts", "p11", "no_deep_frying", ["peanuts"]),
            ("No deep frying or నువ్వులు సర్వపిండి", "p11", "no_deep_frying", ["sesame"]),
            ("Sarva Pindi without deep frying, sesame or peanuts", "p11", "no_deep_frying", ["peanuts", "sesame"]),
            ("Idli without frying or oil", "p13", "no_frying", ["oil"]),
            ("Idli with no deep-frying and oil", "p13", "no_deep_frying", ["oil"]),
            ("No oil or frying, Idli", "p13", "no_frying", ["oil"]),
            ("Idli without frying or ghee", "p13", "no_frying", ["ghee"]),
        ):
            with self.subTest(query=query):
                intent = self.parse(query)
                self.assertEqual(intent["preparation_restrictions"], [method])
                self.assertEqual(intent["excluded_ingredients"], excluded)
                self.assertTrue(screen(self.c, key, intent).blockers)
                self.assertFalse(any(screen(self.samples, k, intent).eligible for k in self.samples.preparations))
        self.check("Idli with no frying, steamed only", "p13", (), {"cake"})
        self.check("Sarva Pindi without deep frying, with peanuts", "p11", (), {"sheet"})

    def test_cooking_medium_cannot_be_inferred_from_paste_or_generic_oil(self):
        for query, key in (
            ("Masala Vada fried in coconut oil", "p15"),
            ("Masala Vada with coconut oil for frying", "p15"),
            ("Pesara Punukulu deep-fried in sesame oil", "p12"),
            ("Garelu fried in peanut oil", "p14"),
            ("Sarva Pindi cooked in groundnut oil", "p11"),
        ):
            with self.subTest(query=query):
                self.check(query, key, ("clarification_required",), set())
        self.check("Masala Vada with coconut oil", "p15", (), set())
        self.check("Garelu with frying oil", "p14", (), set())

    def test_method_modifiers_require_matching_stage_evidence(self):
        for query, key in (("Deep-fried Idli", "p13"), ("Sarva Pindi deep fried", "p11"),
                           ("Air-fried Masala Vada", "p15"), ("Baked Garelu", "p14"),
                           ("Pan-cooked Medu Vada", "p14"), ("Pan-fried Idli", "p13"),
                           ("Fried Idli", "p13"), ("Fried Sarva Pindi", "p11")):
            with self.subTest(query=query):
                intent = self.parse(query)
                self.assertTrue(screen(self.c, key, intent).blockers)
                self.assertFalse(any(screen(self.samples, k, intent).eligible for k in self.samples.preparations))
        self.check("Deep-fried Medu Vada", "p14", (), {"ring"})
        self.check("Deep-fried Masala Vada with chana dal", "p15", (), {"patty"})
        self.check("Fried Medu Vada", "p14", (), {"ring"})
        self.check("Pan-cooked Sarva Pindi", "p11", (), {"sheet"})

    def test_ingredient_qualifier_does_not_collapse_to_generic_title(self):
        for query, ingredient, eligible in (
            ("Urad Vada", "urad dal", {"ring"}),
            ("Urad dal Vada with chana dal", "urad dal", set()),
            ("Split moong Pesara Punukulu", "split moong", set()),
            ("పెసరపప్పు పెసర పునుగులు", "split moong", set()),
            ("Rice-flour Idli", "rice flour", set()),
            ("Sesame oil Sarva Pindi", "sesame oil", set()),
        ):
            with self.subTest(query=query):
                intent = self.parse(query)
                self.assertIn(ingredient, intent["required_ingredients"])
                self.assertEqual({k for k in self.samples.preparations if screen(self.samples, k, intent).eligible},
                                 eligible)
                self.assertEqual({k for k in self.c.preparations if not screen(self.c, k, intent).blockers},
                                 {"p14"} if eligible else set())
        self.check("Vada", "p15", (), {"ring", "patty"})
        self.check("Moong dal Punukulu", "p12", (), {"bean"})
        self.check("Chana Dal Vada", "p15", (), {"patty"})
        self.assertIn("ingredient", self.parse("Urad Vada without urad")["contradictions"])

    def test_previous_candidate_regressions_on_expanded_catalog(self):
        for query in ("Onion free Pesarattu", "Onion-free Pesarattu", "No onion Pesarattu",
                      "Pesarattu onion free", "Pesarattu onion-free", "Pesarattu without onion",
                      "Pesarattu with no onion", "Onion-free plain Pesarattu"):
            intent = self.parse(query)
            self.assertEqual({k for k in self.c.preparations if not screen(self.c, k, intent).blockers},
                             {"p07"}, query)
        for query in ("Non-fried Punugulu", "Non fried Punugulu", "Punugulu non-fried",
                      "Punugulu must be non-fried", "Non-fried Gunta Ponganalu",
                      "Non fried Gunta Ponganalu", "Gunta Ponganalu with no frying",
                      "Gunta Ponganalu with no deep frying"):
            intent = self.parse(query)
            self.assertFalse(any(not screen(self.c, k, intent).blockers for k in self.c.preparations), query)
        for term in ("dosa batter", "dosa-batter", "dosa batters", "dosa-batter and carrot"):
            intent = self.parse(f"Gunta Ponganalu with {term}")
            self.assertFalse(screen(self.c, "p10", intent).blockers)
            self.assertEqual(self.parse(f"Dosa with {term}")["target_dish"], "dosa")
        for query in ("Vegan only under ₹200", "Only chicken", "I am done with paneer",
                      "Dosa with no onion or garlic", "I love Chicken 65. Give me something vegetarian "
                      "without paneer, but keep the crispiness and spicy flavor."):
            self.assertEqual(self.parse(query), parse_intent(query), query)

    def test_interleaved_vocabulary_isolation(self):
        def read(folder):
            current = load(folder)
            intent = parse_intent("Must include nuvvulu", catalog=current)
            self.assertTrue(parse_intent("Must include nuvvulu")["unsupported_constraints"])
            return current.manifest.release, intent["required_ingredients"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(read, [BATCH2, PILOT, CANDIDATE, PILOT] * 4))
        self.assertEqual(results, [("1.2.0", ["sesame"]), ("1.0.0", []),
                                   ("1.1.0", []), ("1.0.0", [])] * 4)


class InvalidBatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = shutil.copytree(BATCH2, Path(temp.name) / "snapshot")
        self.manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))

    def stage(self, **changes):
        (self.root / "manifest.json").write_text(json.dumps({**self.manifest, **changes}), encoding="utf-8")
        return load(self.root)

    def rewrite(self, name, rows):
        content = "".join(json.dumps(row) + "\n" for row in rows)
        path = self.root / (name + ".jsonl")
        path.write_text(content, encoding="utf-8")
        prefix = "".join((base / path.name).read_text(encoding="utf-8") for base in (PILOT, CANDIDATE))
        self.manifest[name + "_sha256"] = hashlib.sha256((prefix + content).encode()).hexdigest()

    def test_invalid_parent_aliases_and_fingerprints_are_isolated(self):
        working = load(BATCH2)
        for fields in ({"parent": "../pilot"}, {"parent": "1.0.0"}, {"release": "1.0.0"},
                       {"preparation_count": 14}, {"ingredients_sha256": "0" * 64},
                       {"preparations_sha256": "0" * 64}):
            with self.assertRaises(ValueError):
                self.stage(**fields)
        alias = self.manifest["ingredient_aliases"][0]["aliases"][0]
        for value in ("Urad Dal", "Pesara-Punukulu", "Plain Pesarattu"):
            alias.update(language="en", value=value)
            with self.assertRaisesRegex(ValueError, "ambiguous alias"):
                self.stage()
        self.assertEqual(working, load(BATCH2))
        self.assertEqual(load().manifest.release, "1.0.0")

    def test_root_cannot_claim_a_child_as_parent_or_another_schema_release(self):
        pilot = shutil.copytree(PILOT, self.root.parent / "pilot")
        path = pilot / "manifest.json"
        original = json.loads(path.read_text(encoding="utf-8"))
        with patch("tasteai.knowledge.PILOT", pilot):
            for change in ({"parent": "1.2.0"}, {"release": "1.1.0"}):
                path.write_text(json.dumps({**original, **change}), encoding="utf-8")
                for folder in (pilot, CANDIDATE, self.root):
                    with self.subTest(change=change, folder=folder.name), self.assertRaises(ValueError):
                        load(folder)

    def test_nested_uncertainty_cycles_and_contradictions(self):
        def read(name):
            return [json.loads(s) for s in (BATCH2 / (name + ".jsonl")).read_text(encoding="utf-8").splitlines()]

        ingredients = read("ingredients")
        whole = next(i for i in ingredients if i["id"] == "whole_urad")
        for key in ("vegetable_oil", "garam_masala", "paste_additives"):
            whole["includes"] = ["urad", key]
            self.rewrite("ingredients", ingredients)
            with self.assertRaisesRegex(ValueError, "incomplete ingredient coverage"):
                self.stage()
        rows = read("preparations")
        ring = next(p for p in rows if p["id"] == "p14")
        ring.update(coverage="partial", diet="unknown")
        self.rewrite("preparations", rows)
        changed = self.stage()
        self.assertEqual(changed.ingredient_status("p14", "urad dal"), "present")
        self.assertEqual(changed.ingredient_status("p14", "onion"), "unknown")
        self.assertIn("paste_additives", changed.composition["p13"].unresolved)
        whole["includes"] = ["rice_idli_batter"]
        self.rewrite("ingredients", ingredients)
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.stage()
        self.rewrite("ingredients", read("ingredients"))
        ring["components"].append(dict(ring["components"][0], state="absent", items=["urad"]))
        self.rewrite("preparations", rows)
        with self.assertRaisesRegex(ValueError, "contradictory"):
            self.stage()
