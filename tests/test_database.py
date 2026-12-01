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
        self.assertIsNone(repository.create_batch())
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

    def test_create_batch_assigns_next_number_from_database(self):
        repository = database_repository.DatabaseRepository()

        class FakeCursor:
            lastrowid = 42

            def __init__(self):
                self.statements = []

            def execute(self, query, parameters=None):
                self.statements.append((query, parameters))

            def fetchone(self):
                if "GET_LOCK" in self.statements[-1][0]:
                    return (1,)
                return None

            def fetchall(self):
                return [(10, 1), (12, 1)]

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def cursor(self):
                return self.fake_cursor

            def commit(self):
                pass

        connection = FakeConnection()
        with patch.object(repository, "connection", return_value=connection):
            batch_id = repository.create_batch()

        self.assertEqual(batch_id, 42)
        insert = next(
            statement
            for statement in connection.fake_cursor.statements
            if "INSERT INTO batches" in statement[0]
        )
        self.assertEqual(insert[1], (3,))
        self.assertIn(
            (
                "UPDATE batches SET batch_number = %s WHERE batch_id = %s",
                (2, 12),
            ),
            connection.fake_cursor.statements,
        )

    def test_batch_totals_are_aggregated_from_database_values(self):
        repository = database_repository.DatabaseRepository()
        queries = []

        class FakeCursor:
            def execute(self, query, parameters=None):
                self.query = query
                self.parameters = parameters
                queries.append(query)

            def fetchone(self):
                return (2, 31, 14, 11, 6, 12500.5, 930.25)

            def fetchall(self):
                if "GROUP BY c.quality" in self.query:
                    return [("GOOD", 14), ("MOLDY", 7), ("UNDEFINED", 6)]
                if "GROUP BY g.pns_grade" in self.query:
                    return [("A", 2), ("B", 1), (None, 3)]
                return []

            def close(self):
                pass

        class FakeConnection:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def cursor(self):
                self.fake_cursor = FakeCursor()
                return self.fake_cursor

        connection = FakeConnection()
        with patch.object(repository, "connection", return_value=connection):
            totals = repository.get_batch_totals()

        self.assertIn("b.item_count > 0", queries[0])
        self.assertEqual(
            totals,
            {
                "batch_count": 2,
                "item_count": 31,
                "good_count": 14,
                "bad_count": 11,
                "foreign_count": 6,
                "weight_grams": 12500.5,
                "total_value": 930.25,
                "quality_counts": {
                    "GOOD": 14,
                    "MOLDY": 7,
                    "UNDEFINED": 6,
                },
                "pns_grade_counts": {"A": 2, "B": 1, "C": 0},
            },
        )

    def test_batch_history_rows_return_moisture_instead_of_pns_score(self):
        repository = database_repository.DatabaseRepository()
        with patch.object(
            repository,
            "get_batches",
            return_value=[
                {
                    "batch_number": 2,
                    "item_count": 3,
                    "good_weight_grams": 150.0,
                    "good_bean_count": 2,
                    "bad_bean_count": 1,
                    "foreign_object_count": 0,
                    "pns_grade": "A",
                    "pns_score": 95,
                    "average_moisture_percent": 0.0,
                }
            ],
        ):
            rows = repository.get_batch_history_rows()

        self.assertEqual(rows[0][-2:], ("A", "0.0"))


if __name__ == "__main__":
    unittest.main()
