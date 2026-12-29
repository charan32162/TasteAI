"""The published pilot is immutable. Mutate only isolated fixtures."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tasteai.food_request import parse_intent
from tasteai.knowledge import PILOT, load, normalize
from tasteai.knowledge.__main__ import main
from tasteai.knowledge.schema import SensoryClaim
from tasteai.knowledge.screen import screen


class SnapshotFixture(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.manifest = json.loads((PILOT / "manifest.json").read_text(encoding="utf-8"))
        self.ingredients, self.rows = [
            [json.loads(line) for line in (PILOT / file).read_text(encoding="utf-8").splitlines()]
            for file in ("ingredients.jsonl", "preparations.jsonl")
        ]

    def stage(self):
        for name, rows in (("ingredients", self.ingredients), ("preparations", self.rows)):
            content = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                              for row in rows)
            self.manifest[name + "_sha256"] = hashlib.sha256(content.encode()).hexdigest()
            (self.root / (name + ".jsonl")).write_text(content, encoding="utf-8")
        (self.root / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        return load(self.root)


class SnapshotTest(SnapshotFixture):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load()

    def test_repeatable_load_and_inventory(self):
        self.assertEqual(self.catalog, self.stage())
        self.assertEqual(load(), self.catalog)
        self.assertEqual(list(self.catalog.preparations), ["p01", "p02", "p03", "p04", "p05", "p06"])
        self.assertEqual(self.catalog.summary(), {
            "release": "1.0.0", "families": 2, "dishes": 4, "preparations": 6,
            "ingredients": 56, "complete": 4, "disputed": 0, "accepted": 0,
            "descriptions": 11, "assessed": 0,
        })
        with self.assertRaises(TypeError):
            self.catalog.preparations["p01"] = None

    def test_exact_script_safe_lookups(self):
        for name in ("గోబీ 65", "కాలీఫ్లవర్ 65", "Gobee-65", "Cauliflower 65", "GOBI 65"):
            self.assertEqual([p.id for p in self.catalog.variants(name)], ["p02", "p03"])
        self.assertEqual(self.catalog.variants("సాదా దోశ"), self.catalog.variants("sada dosa"))
        self.assertEqual(len(self.catalog.variants("saada dosa")), 2)
        self.assertEqual(self.catalog.variants("మసాలా దోశ")[0].id, "p06")
        self.assertFalse(self.catalog.variants("dosa"))
        self.assertNotEqual(normalize("పాలు"), normalize("పలు"))
        for term, key in (("గుడ్డు", "egg"), ("gudlu", "egg"), ("పనీర్", "paneer"),
                          ("paalu", "milk"), ("మినపప్పు", "urad"), ("minapappu", "urad"),
                          ("బియ్యం", "rice"), ("BIYYAM", "rice"), ("నెయ్యి", "ghee"),
                          ("coconut-milk", "coconut_milk"), ("maida", "wheat_flour")):
            self.assertEqual(self.catalog.ingredient(term), key)
        self.assertIsNone(self.catalog.ingredient("rice pudding"))

    def test_selected_paths_and_omitted_sides(self):
        status = self.catalog.ingredient_status
        self.assertEqual(status("p02", "garlic"), "present")
        self.assertEqual(status("p02", "ginger garlic paste"), "present")
        self.assertEqual(status("p02", "green chilli"), "absent")
        self.assertEqual(status("p02", "chilli"), "present")
        self.assertEqual(status("p04", "coconut"), "present")
        self.assertEqual(status("p04", "milk"), "absent")
        self.assertEqual(status("p06", "milk"), "present")
        self.assertEqual(status("p06", "coconut"), "absent")
        self.assertEqual(status("p06", "chana dal"), "present")
        self.assertEqual(status("p06", "unindexed ingredient"), "unknown")
        self.assertEqual(status("p03", "egg"), "unknown")

    def test_duplicate_and_changed_identity(self):
        self.rows[1]["id"] = "p01"
        with self.assertRaisesRegex(ValueError, "duplicate stable ID"):
            self.stage()
        self.rows[1]["id"] = "p02"
        self.rows[1]["scope"] = self.rows[2]["scope"]
        with self.assertRaisesRegex(ValueError, "duplicate preparation scope"):
            self.stage()

    def test_collision_and_invalid_script(self):
        alias = self.manifest["dishes"][1]["aliases"][0]
        for value, message in (("chicken-65", "ambiguous alias"), ("గోబీ", "alias script")):
            alias["value"] = value
            with self.assertRaisesRegex(ValueError, message):
                self.stage()

    def test_sources_and_version_are_scoped(self):
        self.manifest["schema_version"] = "2.0"
        with self.assertRaisesRegex(ValueError, "schema_version"):
            self.stage()
        self.manifest["schema_version"] = "1.0"
        for source in ("invented", "dry", "te1"):
            self.rows[1]["sensory"][0]["sources"] = [source]
            with self.assertRaisesRegex(ValueError, "source"):
                self.stage()

    def test_source_rights_required(self):
        self.manifest["sources"][0]["rights"] = "unknown"
        with self.assertRaisesRegex(ValueError, "rights"):
            self.stage()

    def test_invalid_last_row_cannot_replace_loaded_snapshot(self):
        before = self.catalog.inspect("p06")
        self.rows[-1]["components"][0]["items"].append("bad_key")
        with self.assertRaisesRegex(ValueError, "p06: unknown ingredient"):
            self.stage()
        self.assertEqual(before, self.catalog.inspect("p06"))
        self.rows[-1]["unrecognized"] = True
        with self.assertRaisesRegex(ValueError, "preparations.jsonl:6"):
            self.stage()

    def test_corruption_and_duplicate_json_key(self):
        self.stage()
        path = self.root / "preparations.jsonl"
        raw = path.read_text(encoding="utf-8")
        for content, message in ((raw.replace('{"id":', '{"id":"p99","id":', 1), "duplicate JSON"),
                                 (raw.replace("Dry Chicken", "New Chicken"), "fingerprint"),
                                 (raw + "{\n", "jsonl:7")):
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, message):
                load(self.root)

    def test_cycle_or_incorrect_policy(self):
        milk = next(r for r in self.ingredients if r["id"] == "milk")
        milk.update(policy="compound", includes=["ghee"])
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.stage()
        milk.pop("includes")
        milk["policy"] = "plant"
        with self.assertRaisesRegex(ValueError, "incompatible vegan"):
            self.stage()

    def test_diet_and_completeness_rejections(self):
        for index, field, value, message in (
            (0, "diet", "vegetarian", "unsupported diet"),
            (2, "coverage", "complete", "incomplete ingredient"),
            (2, "diet", "vegan", "unsupported diet"),
            (5, "diet", "vegan", "unsupported diet"),
            (5, "form", "plain", "plain preparation"),
            (4, "review", "accepted", "missing review"),
        ):
            row = self.rows[index]
            previous = row[field]
            row[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, message):
                self.stage()
            row[field] = previous

    def test_false_absence_and_unresolved_coating(self):
        row = self.rows[1]
        row["components"].append({**row["components"][1], "state": "absent", "items": ["wheat"]})
        with self.assertRaisesRegex(ValueError, "contradictory"):
            self.stage()
        row["components"][-1].update(state="unknown", items=["egg"])
        with self.assertRaisesRegex(ValueError, "incomplete ingredient"):
            self.stage()
        row["coverage"] = "partial"
        with self.assertRaisesRegex(ValueError, "unsupported diet"):
            self.stage()

    def test_no_measurement_from_adjectives(self):
        self.assertEqual(set(self.catalog.inspect("p01")["bands"].values()), {"unknown"})
        self.assertFalse(self.catalog.preparations["p03"].sensory)
        claim = self.rows[0]["sensory"][0]
        for band in ("high", "crisp", 0.5):
            claim["band"] = band
            with self.assertRaisesRegex(ValueError, "band"):
                self.stage()

    def test_distinct_ordinal_states_and_disputes(self):
        claim = self.rows[0]["sensory"][0]
        claim.update(kind="assessment", decision="test fixture")
        for band in ("absent", "not_applicable", "neutral", "low", "moderate", "high", "very_high"):
            obj = SensoryClaim.model_validate_json(json.dumps(dict(claim, band=band)))
            self.assertEqual(obj.band, band)
        claim.update(band="conflicting", review="disputed")
        with self.assertRaisesRegex(ValueError, "separate sources"):
            self.stage()

    def test_catalogs_are_separate(self):
        from tasteai.food_reference import catalog
        from tasteai.providers import FictionalDemoProvider
        before = [d.id for d in FictionalDemoProvider().dishes()]
        self.stage()
        self.assertEqual(len(set(before)), 1000)
        self.assertEqual(before, [d.id for d in FictionalDemoProvider().dishes()])
        self.assertFalse(set(before).intersection(self.catalog.preparations))
        self.assertEqual(len(catalog()), 186)

    def test_inspection_reports_recipe_reasons_only(self):
        args = ["knowledge", "--show", "గోబీ 65", "--check", "Gobi 65 no deep frying"]
        with patch("sys.argv", args), redirect_stdout(io.StringIO()) as output:
            main()
        fried, baked = json.loads(output.getvalue())
        self.assertEqual(fried["screening"]["blockers"], ["method_unverified:no_deep_frying"])
        self.assertEqual(baked["screening"], {"blockers": [], "recipe_eligible": False})
        self.assertEqual(baked["dish"]["id"], "d02")
        self.assertIn("oven", {s["id"] for s in baked["sources"]})

    def test_method_history_checks_prior_frying(self):
        query = parse_intent("Gobi 65 no deep frying")
        self.rows[2]["methods_complete"] = False
        self.assertIn("method_unverified:no_deep_frying", screen(self.stage(), "p03", query).blockers)
        self.rows[2].update(methods_complete=True, methods=["deep_fried", "baked"])
        self.assertIn("method_unverified:no_deep_frying", screen(self.stage(), "p03", query).blockers)

    def test_generic_or_missing_frying_oil_cannot_rule_out_peanut(self):
        row = self.rows[1]
        oil = next(part for part in row["components"] if part["role"] == "oil")
        oil["items"] = ["vegetable_oil"]
        with self.assertRaisesRegex(ValueError, "incomplete ingredient"):
            self.stage()
        row.update(coverage="partial", diet="unknown")
        self.assertEqual(self.stage().ingredient_status("p02", "peanut"), "unknown")
        row["components"].remove(oil)
        row["coverage"] = "complete"
        with self.assertRaisesRegex(ValueError, "incomplete ingredient"):
            self.stage()

    def test_secondary_ingredients_and_egg_policy(self):
        row = self.rows[1]
        row["components"][1]["items"].append("egg")
        with self.assertRaisesRegex(ValueError, "unsupported diet"):
            self.stage()
        row["diet"] = "non_vegetarian"
        loaded = self.stage()
        self.assertIn("diet_conflict", screen(loaded, "p02", parse_intent("vegetarian")).blockers)
        self.assertIn("ingredient_conflict:egg", screen(loaded, "p02", parse_intent("no egg")).blockers)

    def test_unresolved_side_and_coconut_milk(self):
        row = self.rows[4]
        row["components"][0]["items"].append("coconut_milk")
        self.assertEqual(self.stage().ingredient_status("p05", "milk"), "absent")
        row["components"].append({**row["components"][0], "role": "side", "items": ["peanut_chutney"]})
        with self.assertRaisesRegex(ValueError, "scope"):
            self.stage()
        row.update(serving="fresh_with_sides", coverage="partial", diet="unknown")
        catalog = self.stage()
        self.assertEqual(catalog.ingredient_status("p05", "peanut"), "present")
        self.assertEqual(catalog.ingredient_status("p05", "paneer"), "unknown")
        self.assertIn("ingredient_conflict:peanuts",
                      screen(catalog, "p05", parse_intent("without peanuts")).blockers)

    def test_disputed_evidence_never_qualifies(self):
        row = self.rows[3]
        row["diet"] = "conflicting"
        with self.assertRaisesRegex(ValueError, "quarantined"):
            self.stage()
        row["review"] = "disputed"
        result = screen(self.stage(), "p04", parse_intent("vegan dosa"))
        self.assertFalse(result.eligible)
        self.assertIn("disputed", result.blockers)
        self.assertIn("diet_unverified", result.blockers)

    def test_sensory_review_requires_specific_support(self):
        # Only this disposable fixture simulates completed human review.
        row = self.rows[3]
        row.update(review="accepted", decision="fixture")
        claim = row["sensory"][0]
        claim.update(kind="assessment", band="high", review="accepted", decision="fixture")
        with self.assertRaisesRegex(ValueError, "source"):
            self.stage()
        self.manifest["sources"].append({
            **self.manifest["sources"][3], "id": "fixture", "purpose": "sensory_assessment",
            "url": "https://example.org/fixture", "applies_to": ["p04"],
        })
        claim["sources"] = ["fixture"]
        catalog = self.stage()
        self.assertTrue(screen(catalog, "p04", parse_intent("must be crispy")).eligible)
        self.assertFalse(screen(catalog, "p04", parse_intent("must be crunchy")).eligible)
        self.assertFalse(screen(catalog, "p04", parse_intent("must be crispy under ₹200")).eligible)

    def test_recipe_cannot_supply_an_offer(self):
        self.rows[1]["price"] = {"kind": "estimated", "inr": 150, "unit": "plate", "source": "fried"}
        with self.assertRaisesRegex(ValueError, "offer prices"):
            self.stage()
