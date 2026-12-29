"""Offline expansion checks. No genuine preparation is promoted by these tests."""

import hashlib
import io
import itertools
import json
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from typing import get_args
from unittest.mock import patch

from tasteai.food_request import parse_intent
from tasteai.knowledge import CANDIDATE, PILOT, load
from tasteai.knowledge.__main__ import main
from tasteai.knowledge.schema import Method
from tasteai.knowledge.screen import _FRYING, _OTHER_STAGES, screen


class RegionalCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate = load(CANDIDATE)
        cls.pilot = load()

    def check(self, key, query, *blockers):
        intent = parse_intent(query, catalog=self.candidate)
        result = screen(self.candidate, key, intent)
        self.assertCountEqual(result.blockers, blockers, query)
        self.assertEqual(result.review, "pending")
        self.assertFalse(result.eligible)

    def test_append_only_inventory(self):
        c = self.candidate
        self.assertEqual(c.manifest.parent, self.pilot.manifest.release)
        self.assertEqual(c.summary(), {
            "release": "1.1.0", "families": 5, "dishes": 7, "preparations": 10,
            "ingredients": 61, "complete": 6, "disputed": 0, "accepted": 0,
            "descriptions": 18, "assessed": 0,
        })
        for field in ("families", "dishes", "sources"):
            original = getattr(self.pilot.manifest, field)
            self.assertEqual(getattr(c.manifest, field)[:len(original)], original)
        for field in ("ingredients", "preparations", "composition", "ingredient_names", "dish_names"):
            for key, value in getattr(self.pilot, field).items():
                self.assertEqual(getattr(c, field)[key], value)
        for key, row in c.preparations.items():
            self.assertEqual(row.review, "pending")
            self.assertIsNone(row.decision)
            self.assertEqual(row.price.kind, "unknown")
            self.assertTrue(all(s.kind == "description" and s.band == "unknown" for s in row.sensory))
            self.assertEqual(len(c.inspect(key)["bands"]), 9)
            self.assertFalse(screen(c, key, parse_intent("", catalog=c)).eligible)

    def test_aliases_and_ordered_pairs(self):
        c = self.candidate
        self.assertEqual(len(c.ingredient_names), 90)
        for alias, key in c.ingredient_names.items():
            name = c.ingredients[key].name
            intent = parse_intent(f"Must contain {alias}", catalog=c)
            self.assertEqual(intent["required_ingredients"], [name], alias)
            self.assertFalse(intent["unsupported_constraints"], alias)
            self.assertIn(name, parse_intent(f"Without {alias}", catalog=c)["excluded_ingredients"])
        names = [i.name for i in c.ingredients.values()]
        pairs = 0
        for first, second in itertools.permutations(names, 2):
            query = f"Must include {first} and {second} without paneer under ₹200"
            intent = parse_intent(query, catalog=c)
            self.assertEqual(intent["required_ingredients"], sorted([first, second]), query)
            self.assertFalse(intent["unsupported_constraints"], query)
            self.assertEqual(intent["excluded_ingredients"], ["paneer"])
            self.assertEqual(intent["budget_max"], 200)
            self.assertFalse(intent["budget_max_inclusive"])
            self.assertEqual("ingredient" in intent["contradictions"], "paneer" in (first, second))
            pairs += 1
        self.assertEqual(pairs, 3660)

    def test_variants_and_telugu_marks(self):
        c = self.candidate
        for phrase, ids in (("పెసరట్టు", ["p07", "p08"]), ("pesara attu", ["p07", "p08"]),
                            ("సాదా పెసరట్టు", ["p07"]), ("Ulli Pesarattu", ["p08"]),
                            ("ఉల్లి పెసరట్టు!", ["p08"]), ("పునుగులు", ["p09"]),
                            ("punukulu", ["p09"]), ("గుంత పొంగనాలు", ["p10"]),
                            ("gunta ponganaalu", ["p10"])):
            self.assertEqual([p.id for p in c.variants(phrase)], ids)
        self.assertIsNone(c.ingredient("పెసల"))
        self.assertEqual(c.ingredient("పెసలు"), "whole_moong")
        self.check("p07", "ఉల్లి పెసరట్టు", "dish")
        self.check("p10", "గుంత పొంగనాలు with క్యారెట్")
        self.check("p10", "Gunta Ponganalu with dosa batter")
        self.check("p10", "Dosa with dosa batter", "dish")

    def test_pesarattu_has_one_batter_and_no_onion_rub(self):
        plain, onion = self.candidate.variants("Pesarattu")
        self.assertEqual(plain.components[:-1], onion.components[:-1])
        self.assertEqual(plain.methods, onion.methods)
        self.assertEqual(plain.methods, ("soaked", "griddled"))
        for p in (plain, onion):
            self.assertTrue(any(c.role == "oil" and "onion" in c.items and c.state == "omitted"
                                for c in p.components))
            for term in ("rice", "ginger", "coriander", "cumin", "green chilli", "sunflower oil"):
                self.assertEqual(self.candidate.ingredient_status(p.id, term), "present")
            for term in ("ghee", "dairy", "split moong", "asafoetida", "urad dal"):
                self.assertEqual(self.candidate.ingredient_status(p.id, term), "absent")
            self.check(p.id, "Pesarattu without dairy")
            self.check(p.id, "Vegan Pesarattu must include green gram")
            self.check(p.id, "Pesarattu with పెసలు and ginger")
            self.check(p.id, "Pesarattu under ₹100", "price_unverified")
            self.check(p.id, "Pesarattu with split moong", "required_unverified:split moong")
        self.check("p07", "Plain Pesarattu without onion")
        self.check("p08", "Plain Pesarattu", "dish")
        self.check("p08", "Onion Pesarattu without onion", "ingredient_conflict:onion")
        self.check("p07", "Onion Pesarattu without onion", "dish")
        self.check("p08", "Pesarattu with onion and ginger")
        self.check("p07", "Pesarattu with onion and ginger", "required_unverified:onion")

    def test_ingredient_forms_and_contradictions(self):
        c = self.candidate
        self.assertEqual(c.ingredient_status("p07", "green gram"), "present")
        self.assertEqual(c.ingredient_status("p07", "whole moong"), "present")
        self.assertEqual(c.ingredient_status("p07", "split moong"), "absent")
        self.check("p07", "Pesarattu with moong dal", "clarification_required")
        self.check("p07", "Pesarattu with pesalu without whole moong",
                   "clarification_required", "ingredient_conflict:whole green moong")
        self.check("p07", "Pesarattu with whole green gram without green gram",
                   "ingredient_conflict:green gram")
        self.check("p07", "Pesarattu must contain ginger and mystery powder", "clarification_required")

    def test_deep_fried_and_unresolved_snacks(self):
        c = self.candidate
        self.assertEqual(c.preparations["p09"].methods, ("soaked", "fermented", "deep_fried"))
        self.assertEqual(c.preparations["p10"].methods, ("oiled_mould",))
        self.assertFalse(c.preparations["p10"].methods_complete)
        for term in ("rice", "urad dal"):
            self.assertEqual(c.ingredient_status("p09", term), "present")
            self.assertEqual(c.ingredient_status("p10", term), "unknown")
        for k in ("p09", "p10"):
            self.check(k, "with no deep frying", "method_unverified:no_deep_frying")
            self.check(k, "with no frying", "method_unverified:no_frying")
            self.check(k, "without peanut", "exclusion_unverified:peanut")
            self.check(k, "vegan only", "diet_unverified")
        self.check("p09", "Punugulu must be crispy", "attribute_unverified:crunch")
        self.check("p09", "Punugulu without frying oil", "ingredient_conflict:frying oil",
                   "method_unverified:no_frying")
        self.check("p10", "Gunta Ponganalu with no onion", "ingredient_conflict:onion")
        self.check("p10", "Gunta Ponganalu must be less oily", "clarification_required")
        self.check("p10", "Gunta Ponganalu without ginger garlic paste",
                   "exclusion_unverified:ginger garlic paste")
        self.check("p10", "Gunta Ponganalu without mystery blend", "exclusion_unverified:mystery blend")
        self.check("p10", "Gunta Ponganalu must be soft", "attribute_unverified:softness")
        self.check("p10", "Gunta Ponganalu less oily")
        for phrase in ("oil free", "oil-free"):
            self.check("p10", f"Gunta Ponganalu {phrase}", "clarification_required")

    def test_candidate_sources_are_scoped_to_the_selected_variant(self):
        c = self.candidate
        for key in ("p07", "p08", "p09", "p10"):
            detail = c.inspect(key)
            p = c.preparations[key]
            sources = {s["id"]: s for s in detail["sources"]}
            self.assertIn(key, sources[p.source]["applies_to"])
            for part in p.components:
                self.assertIn(key, sources[part.source]["applies_to"])
            for claim in p.sensory:
                self.assertEqual(claim.sources, (p.source,))
            for alias in p.aliases:
                self.assertIn(key, sources[alias.source]["applies_to"])

    def test_pilot_screening_parity(self):
        for query in ("Vegetarian alternative to Chicken 65 without paneer",
                      "Plain dosa must be crispy", "Plain dosa must be soft",
                      "Gobi 65 must be baked", "Gobi 65 no deep frying without egg",
                      "Dosa must include rice and ghee", "Gobi 65 must include garlic and onion",
                      "Vegetarian only", "Vegan only under ₹200", "Only chicken", "Chicken only",
                      "Dosa with no paneer", "Something with no meat", "Dosa with no onion or garlic",
                      "Something with a budget under ₹200", "I am done with paneer",
                      "I am done with chicken, suggest something under ₹200"):
            default = parse_intent(query)
            expanded = parse_intent(query, catalog=self.candidate)
            self.assertEqual(default, expanded)
            for key in self.pilot.preparations:
                self.assertEqual(screen(self.candidate, key, expanded), screen(self.pilot, key, default))

    def test_load_order_and_concurrent_reads(self):
        def inspect(folder):
            c = load(folder)
            req = parse_intent("with carrot and pesalu", catalog=c)
            self.assertTrue(parse_intent("with carrot and pesalu")["unsupported_constraints"])
            return c, req["required_ingredients"], req["unsupported_constraints"]

        folders = [PILOT, CANDIDATE, CANDIDATE, PILOT] * 3
        with ThreadPoolExecutor(max_workers=4) as pool:
            reads = list(pool.map(inspect, folders))
        for folder, reading in zip(folders, reads):
            if folder == CANDIDATE:
                self.assertEqual(reading, (self.candidate, ["carrot", "whole green moong"], []))
            else:
                self.assertEqual(reading, (self.pilot, [], ["unverified required ingredient"]))
        self.assertEqual(load(), self.pilot)

    def test_cli_default_and_candidate(self):
        def cli(*args):
            output = io.StringIO()
            with patch.object(sys, "argv", ["inspect", *args]), redirect_stdout(output):
                main()
            return json.loads(output.getvalue())

        self.assertEqual(cli()["preparations"], 6)
        row, = cli("--directory", str(CANDIDATE), "--show", "ulli pesarattu",
                   "--check", "Pesarattu with పెసలు and onion")
        self.assertEqual(row["preparation"]["id"], "p08")
        self.assertEqual(row["screening"], {"blockers": [], "recipe_eligible": False})
        self.assertEqual(cli()["preparations"], 6)


class StagedCatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = shutil.copytree(CANDIDATE, Path(temp.name) / "snapshot")
        self.manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))

    def write(self, name, rows):
        path = self.root / f"{name}.jsonl"
        content = "".join(json.dumps(row) + "\n" for row in rows)
        path.write_text(content, encoding="utf-8")
        combined = (PILOT / path.name).read_text(encoding="utf-8") + content
        self.manifest[name + "_sha256"] = hashlib.sha256(combined.encode()).hexdigest()
        self.manifest[name[:-1] + "_count"] = len(combined.splitlines())

    def stage(self):
        (self.root / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        return load(self.root)

    def test_corruption_never_replaces_a_working_index(self):
        pilot = load()
        good = load(CANDIDATE)
        for field, invalid in (("schema_version", "9.9"), ("parent", "0.9.0"),
                               ("release", "1.0.0"), ("ingredient_count", 5),
                               ("preparations_sha256", "0" * 64)):
            with self.subTest(field=field):
                saved = self.manifest[field]
                self.manifest[field] = invalid
                with self.assertRaises(ValueError):
                    self.stage()
                self.manifest[field] = saved
                self.assertEqual(load(), pilot)
                self.assertTrue(parse_intent("with carrot")["unsupported_constraints"])
                self.assertEqual(good.ingredient_status("p10", "carrot"), "present")
        (self.root / "manifest.json").write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest"):
            load(self.root)
        self.assertEqual(self.stage(), good)

    def test_cross_snapshot_and_cross_kind_collisions(self):
        rows = [json.loads(x) for x in (CANDIDATE / "ingredients.jsonl").read_text(encoding="utf-8").splitlines()]
        for collision in ("RICE!", "plain-dosa", "onion pesarattu", "Whole MOONG"):
            rows[-1]["name"] = collision
            self.write("ingredients", rows)
            with self.assertRaisesRegex(ValueError, "ambiguous alias"):
                self.stage()
        rows[-1]["id"] = "onion"
        self.write("ingredients", rows)
        with self.assertRaisesRegex(ValueError, "duplicate stable ID"):
            self.stage()

    def test_complete_stages_on_separate_synthetic_preparation(self):
        self.assertEqual(set(get_args(Method)), _FRYING | _OTHER_STAGES)
        self.assertTrue(_FRYING.isdisjoint(_OTHER_STAGES))
        self.manifest["sources"].append({
            "id": "sample_source", "purpose": "recipe", "applies_to": ["sample"],
            "credit": "Synthetic test only", "url": "https://example.org/sample",
            "revision": "fixture", "accessed": "2026-12-29", "rights": "link_and_original_facts",
        })
        rows = [json.loads(x) for x in (CANDIDATE / "preparations.jsonl").read_text(encoding="utf-8").splitlines()]
        sample = {
            "id": "sample", "dish": "d07", "name": "Synthetic mould sample", "revision": 1,
            "source": "sample_source", "scope": "Method fixture only", "form": "plain",
            "meal": "breakfast", "serving": "fresh_without_sides", "methods_complete": True,
            "method_locator": "fixture", "methods": ["oiled_mould"], "coverage": "complete",
            "components": [{"role": role, "items": [item], "source": "sample_source",
                            "kind": "curated", "state": "present", "locator": "fixture"}
                           for role, item in (("base", "carrot"), ("oil", "sunflower_oil"))],
            "diet": "vegan", "price": {"kind": "unknown"}, "sensory": [],
            "review": "accepted", "decision": "synthetic fixture only",
        }

        def eligible(query):
            self.write("preparations", [*rows, sample])
            catalog = self.stage()
            return screen(catalog, "sample", parse_intent(query, catalog=catalog)).eligible

        self.assertTrue(eligible("With carrot and no deep frying"))
        for query in ("no frying", "must be less oily", "oil free", "no oil", "must be crispy",
                      "must be baked", "must be steamed", "under ₹100", "without carrot"):
            self.assertFalse(eligible(query), query)
        sample["methods_complete"] = False
        self.assertFalse(eligible("no deep frying"))
        sample["methods_complete"] = True
        sample["methods"].append("deep_fried")
        self.assertFalse(eligible("no deep frying"))
        sample["methods"] = ["oiled_mould"]
        sample["review"] = "disputed"
        self.assertFalse(eligible("with carrot"))
        sample["components"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete ingredient"):
            eligible("with carrot")
