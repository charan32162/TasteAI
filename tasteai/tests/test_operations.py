import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tasteai.operations import METRICS_PATH, install_metrics


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        install_metrics(self.app, lambda: SimpleNamespace(id=7))

        @self.app.get("/food/{food_id}")
        def food(food_id: str):
            return {"id": food_id}

        @self.app.get("/error")
        def error():
            raise RuntimeError("private exception")

        self.client = TestClient(self.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def test_access_denied_by_default_or_malformed_list(self):
        for raw in ("", "8", "7,", "7,admin", "*", "07"):
            with self.subTest(raw=raw), patch.dict(os.environ, TASTEAI_METRICS_USER_IDS=raw):
                self.assertEqual(self.client.get(METRICS_PATH).status_code, 403)

    @patch.dict(os.environ, TASTEAI_METRICS_USER_IDS="9, 7")
    def test_aggregates_only_route_templates_and_status_classes(self):
        for item in ("private1", "private2"):
            self.client.get(f"/food/{item}?q=personal", headers={"X-Request-ID": "sensitive"})
        self.client.get("/unmatched-private")
        self.client.get("/error")
        response = self.client.get(METRICS_PATH)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        snapshot = response.json()
        rows = {item["route"]: item for item in snapshot["routes"]}
        self.assertEqual(set(rows), {"unmatched", "/food/{food_id}", "/error"})
        self.assertEqual(rows["unmatched"]["status_classes"], {"4xx": 1})
        self.assertEqual(rows["/error"]["status_classes"], {"5xx": 1})
        self.assertEqual(rows["/food/{food_id}"]["requests"], 2)
        self.assertEqual(sum(rows["/food/{food_id}"]["latency_buckets_ms"].values()), 2)
        for secret in ("private", "personal", "sensitive"):
            self.assertNotIn(secret, json.dumps(snapshot))

    def test_api_requires_authenticated_account(self):
        from tasteai.app import app
        with patch.dict(os.environ, TASTEAI_METRICS_USER_IDS="7"):
            with patch.dict(os.environ, TASTEAI_AUTO_CREATE_SCHEMA="false"):
                with TestClient(app) as client:
                    self.assertEqual(client.get(METRICS_PATH).status_code, 401)
