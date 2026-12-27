import os
import unittest
from unittest.mock import patch

from tasteai.app import auto_initialize_catalog
from tasteai.database import DEFAULT_DATABASE_URL


class StartupTests(unittest.TestCase):
    @patch("tasteai.app.DATABASE_URL", DEFAULT_DATABASE_URL)
    @patch.dict(os.environ, {}, clear=True)
    def test_only_default_development_database_initializes_implicitly(self):
        self.assertTrue(auto_initialize_catalog())
        with patch("tasteai.app.DATABASE_URL", "sqlite:///custom.db"):
            self.assertFalse(auto_initialize_catalog())
        with patch.dict(os.environ, TASTEAI_ENV="production"):
            self.assertFalse(auto_initialize_catalog())
        os.environ["TASTEAI_AUTO_CREATE_SCHEMA"] = "false"
        self.assertFalse(auto_initialize_catalog())
        os.environ["TASTEAI_AUTO_CREATE_SCHEMA"] = "yes"
        with self.assertRaisesRegex(RuntimeError, "true or false"):
            auto_initialize_catalog()
