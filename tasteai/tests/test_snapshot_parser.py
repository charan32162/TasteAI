"""The inspection CLI and the live parser must never share alternate vocabulary."""

import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import replace
from unittest.mock import patch

from tasteai.food_request import parse_intent
from tasteai.knowledge import load
from tasteai.knowledge.__main__ import main
from tasteai.tests.test_food_knowledge import SnapshotFixture


class SnapshotParserTests(SnapshotFixture):
    def setUp(self):
        super().setUp()
        self.ingredients.append({"id": "carrot", "name": "carrot", "policy": "plant"})
        self.manifest["ingredient_count"] += 1
        self.rows[3]["components"][0]["items"].append("carrot")
        self.alternate = self.stage()

    def test_directory_owns_cli_vocabulary(self):
        output = io.StringIO()
        argv = ["inspect", "--directory", str(self.root), "--show", "p04", "--check", "Dosa with carrot"]
        with patch.object(sys, "argv", argv), redirect_stdout(output):
            main()
        result = json.loads(output.getvalue())[0]["screening"]
        self.assertEqual(result, {"blockers": [], "recipe_eligible": False})
        self.assertTrue(parse_intent("Dosa with carrot")["unsupported_constraints"])

    def test_interleaved_requests_use_their_own_index(self):
        pilot = load()

        def parse(catalog):
            intent = parse_intent("Dosa must contain carrot and rice", catalog=catalog)
            return intent["required_ingredients"], intent["unsupported_constraints"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            catalogs = [self.alternate, None, pilot, self.alternate, pilot, None] * 12
            results = list(pool.map(parse, catalogs))
        for catalog, result in zip(catalogs, results):
            expected = (["carrot", "rice"], []) if catalog is self.alternate else (
                ["rice"], ["unverified required ingredient"])
            self.assertEqual(result, expected)

    def test_empty_index_is_not_replaced_by_default(self):
        empty = replace(self.alternate, ingredient_names={})
        self.assertTrue(parse_intent("with rice", catalog=empty)["unsupported_constraints"])
