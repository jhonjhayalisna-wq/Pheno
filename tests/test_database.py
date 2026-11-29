import os
import unittest
from pathlib import Path
from unittest.mock import patch

from database import db_config
from database import repository as database_repository


class DatabaseConfigTests(unittest.TestCase):
    def test_config_uses_environment_and_allows_xampp_empty_password(self):
        environment = {
            "PHENOCOATER_DB_NAME": "phenocoater",
            "PHENOCOATER_DB_USER": "root",
            "PHENOCOATER_DB_PASSWORD": "",
        }
        with (
            patch.dict(os.environ, environment, clear=True),
            patch.object(
                db_config,
                "_PROJECT_ENV_FILE",
                Path("missing-phenocoater-test.env"),
            ),
        ):
            config = db_config.load_db_config()

        self.assertEqual(config["host"], "127.0.0.1")
        self.assertEqual(config["port"], 3306)
        self.assertEqual(config["database"], "phenocoater")
        self.assertEqual(config["password"], "")

    def test_config_requires_user_and_database(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(
                db_config,
                "_PROJECT_ENV_FILE",
                Path("missing-phenocoater-test.env"),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "DB_NAME and"):
                db_config.load_db_config()

    def test_config_rejects_invalid_port(self):
        environment = {
            "PHENOCOATER_DB_NAME": "phenocoater",
            "PHENOCOATER_DB_USER": "root",
            "PHENOCOATER_DB_PORT": "not-a-port",
        }
        with (
            patch.dict(os.environ, environment, clear=True),
            patch.object(
                db_config,
                "_PROJECT_ENV_FILE",
                Path("missing-phenocoater-test.env"),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "must be an integer"):
                db_config.load_db_config()


class DatabaseRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.pooling_patch = patch.object(
            database_repository,
            "pooling",
            None,
        )
        self.pooling_patch.start()

    def tearDown(self):
        self.pooling_patch.stop()

    def test_unavailable_database_does_not_break_application_operations(self):
        repository = database_repository.DatabaseRepository()
        reported_errors = []
        repository.set_error_handler(reported_errors.append)

        self.assertFalse(repository.enabled)
        self.assertIsNone(repository.create_batch(1))
        self.assertFalse(repository.save_weight_reading(1, 200.0))
        self.assertIsNone(repository.save_bean(1, "202611290001"))
        self.assertEqual(repository.get_batches(), [])
        self.assertTrue(reported_errors)

    def test_invalid_spectrum_shape_is_reported_without_connecting(self):
        repository = database_repository.DatabaseRepository()
        reported_errors = []
        repository.set_error_handler(reported_errors.append)

        self.assertFalse(repository.save_nir_scans(1, [[1.0] * 18]))
        self.assertIn("three 18-channel scans", reported_errors[-1])


if __name__ == "__main__":
    unittest.main()
