import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


class MigrationTests(unittest.TestCase):
    def test_existing_account_survives_learning_upgrade_and_downgrade(self):
        db = create_engine("sqlite://")
        self.addCleanup(db.dispose)
        config = Config()
        config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
        with patch("tasteai.database.engine", db):
            previous = "4cee407da920"
            command.upgrade(config, previous)
            with db.begin() as connection:
                connection.execute(text(
                    "INSERT INTO users (id, name, email, password_hash, created_at) "
                    "VALUES (1, 'Test', 'test@example.test', 'fixture', CURRENT_TIMESTAMP)"
                ))
                connection.execute(text(
                    "INSERT INTO taste_profiles (user_id, features, feature_provenance, "
                    "preferred_cuisines, liked_ingredients, disliked_ingredients, dietary_restrictions, updated_at) "
                    "VALUES (1, '{}', '{}', '[]', '[]', '[]', '[\"vegan\"]', CURRENT_TIMESTAMP)"
                ))
            command.upgrade(config, "head")
            with db.connect() as connection:
                self.assertEqual(connection.execute(text(
                    "SELECT learning_enabled, learning_base FROM taste_profiles")).one(), (1, None))
            command.downgrade(config, previous)
            self.assertNotIn("learning_context", {col["name"] for col in inspect(db).get_columns("food_events")})
            command.upgrade(config, "head")
            with db.connect() as connection:
                self.assertEqual(connection.scalar(text(
                    "SELECT dietary_restrictions FROM taste_profiles WHERE user_id=1")), '["vegan"]')
                self.assertEqual(connection.scalar(text("SELECT name FROM users WHERE id=1")), "Test")
