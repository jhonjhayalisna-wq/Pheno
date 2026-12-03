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
        self.assertFalse(repository.check_connection())
        self.assertIsNone(repository.create_batch())
        self.assertFalse(repository.save_weight_reading(1, 200.0))
        self.assertIsNone(repository.save_bean(1, "202611290001"))
        self.assertEqual(repository.get_batches(), [])
        self.assertTrue(reported_errors)

    def test_connection_check_reports_success_and_failure(self):
        repository = database_repository.DatabaseRepository()

        class FakeCursor:
            def __init__(self, result):
                self.result = result
                self.query = None

            def execute(self, query):
                self.query = query

            def fetchone(self):
                return self.result

            def close(self):
                pass

        class FakeConnection:
            def __init__(self, result):
                self.fake_cursor = FakeCursor(result)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def cursor(self):
                return self.fake_cursor

        repository._pool = object()
        connection = FakeConnection((1,))
        with patch.object(
            repository,
            "connection",
            return_value=connection,
        ):
            self.assertTrue(repository.check_connection())
        self.assertEqual(connection.fake_cursor.query, "SELECT 1")
        self.assertEqual(repository.error, "")

        with patch.object(
            repository,
            "connection",
            side_effect=OSError("database unavailable"),
        ):
            self.assertFalse(repository.check_connection())
        self.assertIn("database unavailable", repository.error)

    def test_invalid_spectrum_shape_is_reported_without_connecting(self):
        repository = database_repository.DatabaseRepository()
        reported_errors = []
        repository.set_error_handler(reported_errors.append)

        self.assertFalse(repository.save_nir_scans(1, [[1.0] * 18]))
        self.assertIn("three 18-channel scans", reported_errors[-1])

    def test_non_good_nir_sample_does_not_save_moisture(self):
        repository = database_repository.DatabaseRepository()

        class FakeCursor:
            def __init__(self):
                self.statements = []

            def execute(self, query, parameters=None):
                self.statements.append((query, parameters))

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
            saved = repository.save_nir_sample(
                bean_id=1,
                classification="MOLDY",
                confidence=0.9,
                classifier_model_file="classifier.pkl",
                spectra=[[1.0] * 18 for _ in range(3)],
                moisture_percent=7.0,
                moisture_model_file="moisture.pkl",
            )

        self.assertTrue(saved)
        statements = connection.fake_cursor.statements
        self.assertTrue(
            any(
                "DELETE FROM moisture_results" in query
                for query, _ in statements
            )
        )
        self.assertFalse(
            any(
                "INSERT INTO moisture_results" in query
                for query, _ in statements
            )
        )

        good_connection = FakeConnection()
        with patch.object(
            repository,
            "connection",
            return_value=good_connection,
        ):
            saved_good_sample = repository.save_nir_sample(
                bean_id=2,
                classification="GOOD",
                confidence=0.9,
                classifier_model_file="classifier.pkl",
                spectra=[[1.0] * 18 for _ in range(3)],
                moisture_percent=7.0,
                moisture_model_file="moisture.pkl",
            )

        self.assertTrue(saved_good_sample)
        good_statements = good_connection.fake_cursor.statements
        self.assertTrue(
            any(
                "INSERT INTO moisture_results" in query
                for query, _ in good_statements
            )
        )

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

    def test_finalize_batch_persists_total_price(self):
        repository = database_repository.DatabaseRepository()

        class FakeCursor:
            rowcount = 1

            def __init__(self):
                self.statements = []

            def execute(self, query, parameters=None):
                self.statements.append((query, parameters))

            def fetchone(self):
                return None

            def close(self):
                pass

        class FakeConnection:
            def __enter__(self):
                self.fake_cursor = FakeCursor()
                return self

            def __exit__(self, *_args):
                pass

            def cursor(self):
                return self.fake_cursor

            def commit(self):
                pass

        connection = FakeConnection()
        with patch.object(repository, "connection", return_value=connection):
            finalized = repository.finalize_batch(
                batch_id=42,
                item_count=1,
                good_count=1,
                bad_count=0,
                foreign_count=0,
                weight_grams=100.0,
                good_weight_grams=100.0,
                average_moisture=None,
                total_price=12.34,
                pns_item_count=1,
                pns_grade="A",
                pns_score=100,
            )

        update, parameters = next(
            statement
            for statement in connection.fake_cursor.statements
            if "UPDATE batches" in statement[0]
        )
        self.assertTrue(finalized)
        self.assertIn("total_price = %s", update)
        self.assertEqual(parameters[-2], 12.34)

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
                if "GROUP BY final_quality" in self.query:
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
        self.assertIn("COALESCE(SUM(b.total_price), 0)", queries[0])
        self.assertIn("LEFT JOIN nir_results AS nir", queries[1])
        self.assertIn("GROUP BY final_quality", queries[1])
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

    def test_processed_batches_use_dashboard_processed_definition(self):
        repository = database_repository.DatabaseRepository()
        batch_rows = [
            {
                "batch_id": 42,
                "batch_number": 5,
                "completed_at": None,
                "started_at": None,
            }
        ]

        class FakeCursor:
            query = ""
            parameters = None

            def execute(self, query, parameters=None):
                self.query = query
                self.parameters = parameters

            def fetchall(self):
                return batch_rows

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def cursor(self, dictionary=False):
                self.dictionary = dictionary
                return self.fake_cursor

        connection = FakeConnection()
        with patch.object(repository, "connection", return_value=connection):
            rows = repository.get_processed_batches()

        self.assertTrue(connection.dictionary)
        self.assertIn("b.status <> 'ACTIVE'", connection.fake_cursor.query)
        for data_column in (
            "b.item_count",
            "b.good_bean_count",
            "b.bad_bean_count",
            "b.foreign_object_count",
        ):
            self.assertIn(f"{data_column} > 0", connection.fake_cursor.query)
        self.assertIn("ORDER BY b.batch_number DESC", connection.fake_cursor.query)
        self.assertIsNone(connection.fake_cursor.parameters)
        self.assertEqual(rows, batch_rows)

    def test_batch_defect_counts_filter_with_parameterized_batch_id(self):
        repository = database_repository.DatabaseRepository()

        class FakeCursor:
            query = ""
            parameters = None

            def execute(self, query, parameters=None):
                self.query = query
                self.parameters = parameters

            def fetchall(self):
                return [("Moldy", 2), ("slaty", 1)]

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

        connection = FakeConnection()
        with patch.object(repository, "connection", return_value=connection):
            counts = repository.get_defect_counts_for_batch(42)

        query = connection.fake_cursor.query
        self.assertIn("JOIN beans AS bean", query)
        self.assertIn("JOIN camera_classifications AS c", query)
        self.assertIn("LEFT JOIN nir_results AS nir", query)
        self.assertIn("UPPER(c.quality) = 'GOOD'", query)
        self.assertIn("UPPER(nir.classification) = 'SLATTY'", query)
        self.assertIn("GROUP BY final_quality", query)
        self.assertIn("b.batch_id = %s", query)
        self.assertEqual(connection.fake_cursor.parameters, (42,))
        self.assertEqual(counts, {"MOLDY": 2, "SLATY": 1})

    def test_batch_schema_migrates_total_value_to_total_price(self):
        schema_path = Path(__file__).parents[1] / "database" / "schema.sql"
        schema = schema_path.read_text(encoding="utf-8")

        self.assertTrue(schema.startswith("-- PhenoCoater MySQL/MariaDB schema."))
        for table in (
            "batches",
            "beans",
            "camera_classifications",
            "nir_results",
            "moisture_results",
            "nir_scans",
            "sorting_results",
            "weight_readings",
            "batch_grades",
            "pricing_snapshots",
            "system_events",
        ):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", schema)
        self.assertIn(
            "ALTER TABLE batches CHANGE COLUMN total_value total_price",
            schema,
        )
        self.assertIn(
            "total_price DECIMAL(14, 2) NOT NULL DEFAULT 0",
            schema,
        )
        self.assertNotIn("  total_value DECIMAL", schema)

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
                    "total_price": 123.45,
                    "pns_grade": "A",
                    "pns_score": 95,
                    "average_moisture_percent": 0.0,
                }
            ],
        ):
            rows = repository.get_batch_history_rows()

        self.assertEqual(rows[0][5], "0.0")
        self.assertEqual(rows[0][6], "A")
        self.assertEqual(rows[0][7], "₱ 123.45")


if __name__ == "__main__":
    unittest.main()
