import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tasteai.evaluation.v3 import cases
from tasteai.lab import catalog_index
from tasteai.neural import NeuralIndex, index_vectors, optional_compare


class FakeEncoder:
    revision = "test-v1"

    def encode(self, texts):
        return np.array([[1, 0] for text in texts], dtype=np.float32)


class NeuralTests(unittest.TestCase):
    def test_persistence_incremental_update_version_and_rebuild(self):
        encoder = FakeEncoder()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.db"
            self.assertEqual(index_vectors(path, encoder, ["a", "a", "b"])[1], 2)
            self.assertEqual(index_vectors(path, encoder, ["b", "a"])[1], 0)
            self.assertEqual(index_vectors(path, encoder, ["b", "c"])[1], 1)
            encoder.revision = "v2"
            self.assertEqual(index_vectors(path, encoder, ["b", "c"])[1], 2)
            self.assertEqual(index_vectors(path, encoder, ["b", "c"], True)[1], 2)

    def test_reranking_restricts_candidates_and_handles_timeout(self):
        index = catalog_index()
        net = object.__new__(NeuralIndex)
        net.docs = [d.name for d in index.items]
        net.model = FakeEncoder()
        net.vectors = net.model.encode(net.docs)
        net.cross = unittest.mock.Mock()
        net.cross.encode.return_value = [0., 0.]
        rows = {}
        report = net.compare(index, "rice", {2,4,6}, rows, {}, k=2, source="dense")
        self.assertEqual(report["candidates"], 2)
        self.assertEqual(rows["cross"], [(2, .5), (4, .5)])
        rows = {}
        self.assertEqual(net.compare(index, "rice", {2}, rows, {}, timeout_ms=0)["status"], "timeout")
        self.assertNotIn("cross", rows)
        self.assertEqual(rows["dense"], [(2, 1.)])

    def test_offline_failure_does_not_remove_lexical_results(self):
        rows = {"lexical": [(1,.5)]}
        with patch.dict(os.environ, TASTEAI_NEURAL="cross"), patch("tasteai.neural._load", side_effect=OSError):
            self.assertEqual(optional_compare(None, "rice", set(), rows, {})["fallback"], "lexical")
        self.assertEqual(rows, {"lexical": [(1,.5)]})

    def test_splits_and_labels(self):
        queries = list(cases(catalog_index().items))
        self.assertEqual(len(set(q[2] for q in queries)), 258)
        self.assertTrue(all(not q[3] for q in queries[-8:]))

    @unittest.skipUnless(os.getenv("TASTEAI_TEST_NEURAL") == "true", "Optional local CPU models")
    def test_pinned_models_end_to_end(self):
        from tasteai.lab import compare, Experiment
        with patch.dict(os.environ, TASTEAI_NEURAL="cross"):
            data = compare(Experiment(query="vegan rice", budget_max=250))
        self.assertEqual(data["neural"]["status"], "ok")
        self.assertTrue(data["methods"]["cross"])
        ids = {item.id for item in catalog_index().items if item.price_inr <= 250
               and item.attributes["dataset_metadata"]["diet"] == "vegan"}
        for key in ("dense", "fusion", "blend", "cross"):
            self.assertTrue(all(row["id"] in ids for row in data["methods"][key]))
