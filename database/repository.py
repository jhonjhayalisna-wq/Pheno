from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

try:
    from mysql.connector import pooling
except ImportError:
    pooling = None

from .db_config import load_db_config


_LOGGER = logging.getLogger(__name__)
_WAVELENGTHS = (
    410, 435, 460, 485, 510, 535, 560, 585, 610,
    645, 680, 705, 730, 760, 810, 860, 900, 940,
)


class DatabaseRepository:
    _shared_pool: Any | None = None
    _pool_lock = threading.Lock()

    def __init__(self) -> None:
        self._pool: Any | None = None
        self.error = ""
        self._error_handler: Callable[[str], None] | None = None
        self._last_reported_error = ""
        self._last_weight_saved_at = 0.0

        if pooling is None:
            self._record_error(
                "mysql-connector-python is not installed; database "
                "persistence is disabled."
            )
            return

        try:
            with self._pool_lock:
                if self._shared_pool is None:
                    self.__class__._shared_pool = (
                        pooling.MySQLConnectionPool(
                            pool_name="phenocoater_pool",
                            pool_size=3,
                            pool_reset_session=True,
                            **load_db_config(),
                        )
                    )
                self._pool = self._shared_pool
        except Exception as exc:
            self._record_error(
                f"Database is not configured or available: {exc}"
            )

    @property
    def enabled(self) -> bool:
        return self._pool is not None

    def set_error_handler(self, handler: Callable[[str], None]) -> None:
        self._error_handler = handler

    def connection(self) -> Any:
        if self._pool is None:
            raise RuntimeError(
                "Database is unavailable; see the earlier configuration error."
            )
        return self._pool.get_connection()

    def check_connection(self) -> bool:
        if not self.enabled:
            return False

        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute("SELECT 1")
                    if cursor.fetchone() is None:
                        raise RuntimeError(
                            "The database connectivity check returned no result."
                        )
                finally:
                    self._close_cursor(cursor)
            self._clear_error()
            return True
        except Exception as exc:
            self._record_error(
                f"Database connectivity check failed: {exc}"
            )
            return False

    def _record_error(self, message: str) -> None:
        self.error = message
        if message != self._last_reported_error:
            _LOGGER.error("%s", message)
            self._last_reported_error = message
            if self._error_handler is not None:
                try:
                    self._error_handler(message)
                except Exception:
                    _LOGGER.exception("Database error handler failed.")

    def _clear_error(self) -> None:
        self.error = ""
        self._last_reported_error = ""

    @staticmethod
    def _close_cursor(cursor: Any) -> None:
        try:
            cursor.close()
        except Exception:
            _LOGGER.debug("Could not close a database cursor.", exc_info=True)

    @staticmethod
    def _ensure_continuous_batch_numbers(cursor: Any) -> tuple[int, bool]:
        cursor.execute(
            "SELECT batch_id, batch_number FROM batches ORDER BY batch_id"
        )
        rows = cursor.fetchall()
        changed = False
        for expected_number, row in enumerate(rows, start=1):
            if isinstance(row, dict):
                batch_id = int(row["batch_id"])
                current_number = int(row["batch_number"])
            else:
                batch_id, current_number = map(int, row)
            if current_number != expected_number:
                cursor.execute(
                    "UPDATE batches SET batch_number = %s WHERE batch_id = %s",
                    (expected_number, batch_id),
                )
                changed = True
        return len(rows) + 1, changed

    def create_batch(self) -> int | None:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                lock_name = "phenocoater_batch_number"
                lock_acquired = False
                try:
                    cursor.execute(
                        "SELECT GET_LOCK(%s, %s)",
                        (lock_name, 10),
                    )
                    lock_row = cursor.fetchone()
                    if lock_row is None or lock_row[0] != 1:
                        raise RuntimeError(
                            "Could not acquire the batch-number lock."
                        )
                    lock_acquired = True
                    batch_number, _ = self._ensure_continuous_batch_numbers(
                        cursor
                    )
                    cursor.execute(
                        "INSERT INTO batches (batch_number) VALUES (%s)",
                        (batch_number,),
                    )
                    batch_id = cursor.lastrowid
                    connection.commit()
                    self._clear_error()
                    return int(batch_id) if batch_id else None
                finally:
                    if lock_acquired:
                        cursor.execute(
                            "SELECT RELEASE_LOCK(%s)",
                            (lock_name,),
                        )
                        cursor.fetchone()
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not create database batch: {exc}")
            return None

    def get_batch_number(self, batch_id: int) -> int | None:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        "SELECT batch_number FROM batches WHERE batch_id = %s",
                        (batch_id,),
                    )
                    row = cursor.fetchone()
                    self._clear_error()
                    return int(row[0]) if row is not None else None
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not retrieve database batch number: {exc}")
            return None

    def save_pricing_snapshot(
        self,
        batch_id: int,
        base_price_per_kg: float,
        moisture_grade_scores: dict[str, float],
        pns_grade_scores: dict[str, float],
        moisture_effect_percent: int,
    ) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO pricing_snapshots
                          (batch_id, base_price_per_kg,
                           moisture_score_a, moisture_score_b,
                           moisture_score_c, pns_score_a, pns_score_b,
                           pns_score_c, moisture_effect_percent)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE
                          base_price_per_kg = VALUES(base_price_per_kg),
                          moisture_score_a = VALUES(moisture_score_a),
                          moisture_score_b = VALUES(moisture_score_b),
                          moisture_score_c = VALUES(moisture_score_c),
                          pns_score_a = VALUES(pns_score_a),
                          pns_score_b = VALUES(pns_score_b),
                          pns_score_c = VALUES(pns_score_c),
                          moisture_effect_percent =
                            VALUES(moisture_effect_percent)
                        """,
                        (
                            batch_id,
                            base_price_per_kg,
                            moisture_grade_scores["A"],
                            moisture_grade_scores["B"],
                            moisture_grade_scores["C"],
                            pns_grade_scores["A"],
                            pns_grade_scores["B"],
                            pns_grade_scores["C"],
                            moisture_effect_percent,
                        ),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save pricing snapshot: {exc}")
            return False

    def save_weight_reading(
        self,
        batch_id: int | None,
        weight_grams: float,
    ) -> bool:
        now = time.monotonic()
        if (
            self._last_weight_saved_at > 0
            and now - self._last_weight_saved_at < 1.0
        ):
            return True

        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO weight_readings
                          (batch_id, weight_grams)
                        VALUES (%s, %s)
                        """,
                        (batch_id, round(weight_grams, 3)),
                    )
                    connection.commit()
                    self._last_weight_saved_at = now
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save load-cell reading: {exc}")
            return False

    def save_bean(self, batch_id: int, external_bean_id: str) -> int | None:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO beans (batch_id, external_bean_id)
                        VALUES (%s,%s)
                        ON DUPLICATE KEY UPDATE
                          bean_id = LAST_INSERT_ID(bean_id)
                        """,
                        (batch_id, external_bean_id),
                    )
                    bean_id = cursor.lastrowid
                    connection.commit()
                    self._clear_error()
                    return int(bean_id) if bean_id else None
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save bean record: {exc}")
            return None

    def save_processed_sample(
        self,
        batch_id: int,
        external_bean_id: str,
        quality: str,
        confidence: float,
        model_file: str | None,
        sorting_decision: str,
    ) -> int | None:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO beans (batch_id, external_bean_id)
                        VALUES (%s,%s)
                        ON DUPLICATE KEY UPDATE
                          bean_id = LAST_INSERT_ID(bean_id)
                        """,
                        (batch_id, external_bean_id),
                    )
                    bean_id = cursor.lastrowid
                    if not bean_id:
                        raise RuntimeError("The bean record has no database ID.")
                    cursor.execute(
                        """
                        INSERT INTO camera_classifications
                          (bean_id, quality, confidence, model_file)
                        VALUES (%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE
                          quality = VALUES(quality),
                          confidence = VALUES(confidence),
                          model_file = VALUES(model_file)
                        """,
                        (bean_id, quality, confidence, model_file),
                    )
                    cursor.execute(
                        """
                        INSERT INTO sorting_results
                          (bean_id, sorting_decision, sorting_status)
                        VALUES (%s,%s,'SENT')
                        ON DUPLICATE KEY UPDATE
                          sorting_decision = VALUES(sorting_decision),
                          sorting_status = 'SENT'
                        """,
                        (bean_id, sorting_decision),
                    )
                    connection.commit()
                    self._clear_error()
                    return int(bean_id)
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save processed sample: {exc}")
            return None


    def save_camera_classification(
        self,
        bean_id: int,
        quality: str,
        confidence: float | None,
        model_file: str | None,
    ) -> bool:
        return self._save_classification(
            "camera_classifications",
            "quality",
            bean_id,
            quality,
            confidence,
            model_file,
        )

    def save_nir_result(
        self,
        bean_id: int,
        classification: str,
        confidence: float | None,
        model_file: str | None,
    ) -> bool:
        return self._save_classification(
            "nir_results",
            "classification",
            bean_id,
            classification,
            confidence,
            model_file,
        )

    def _save_classification(
        self,
        table: str,
        classification_column: str,
        bean_id: int,
        classification: str,
        confidence: float | None,
        model_file: str | None,
    ) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        f"""
                        INSERT INTO {table}
                          (bean_id, {classification_column}, confidence,
                           model_file)
                        VALUES (%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE
                          {classification_column} = VALUES({classification_column}),
                          confidence = VALUES(confidence),
                          model_file = VALUES(model_file)
                        """,
                        (bean_id, classification, confidence, model_file),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save {table}: {exc}")
            return False

    def save_nir_scans(
        self,
        bean_id: int,
        spectra: Iterable[Iterable[float]],
    ) -> bool:
        scans = [list(scan) for scan in spectra]
        if len(scans) != 3 or any(len(scan) != 18 for scan in scans):
            self._record_error(
                "A bean's NIR data must contain exactly three 18-channel scans."
            )
            return False

        columns = ", ".join(
            f"channel_{wavelength}_nm" for wavelength in _WAVELENGTHS
        )
        placeholders = ", ".join(["%s"] * 20)
        updates = ", ".join(
            f"{column} = VALUES({column})"
            for column in (
                f"channel_{wavelength}_nm" for wavelength in _WAVELENGTHS
            )
        )
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    for scan_number, scan in enumerate(scans, start=1):
                        cursor.execute(
                            f"""
                            INSERT INTO nir_scans
                              (bean_id, scan_number, {columns})
                            VALUES ({placeholders})
                            ON DUPLICATE KEY UPDATE {updates}
                            """,
                            (bean_id, scan_number, *scan),
                        )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save NIR scans: {exc}")
            return False

    def save_nir_sample(
        self,
        bean_id: int,
        classification: str | None,
        confidence: float | None,
        classifier_model_file: str | None,
        spectra: Iterable[Iterable[float]],
        moisture_percent: float | None,
        moisture_model_file: str | None,
    ) -> bool:
        scans = [list(scan) for scan in spectra]
        is_good_classification = (
            classification is not None
            and classification.strip().casefold() == "good"
        )
        if not is_good_classification:
            moisture_percent = None
        if not classification and not scans and moisture_percent is None:
            return True
        if scans and (
            len(scans) != 3 or any(len(scan) != 18 for scan in scans)
        ):
            self._record_error(
                "A bean's NIR data must contain exactly three 18-channel scans."
            )
            return False

        columns = ", ".join(
            f"channel_{wavelength}_nm" for wavelength in _WAVELENGTHS
        )
        placeholders = ", ".join(["%s"] * 20)
        updates = ", ".join(
            f"{column} = VALUES({column})"
            for column in (
                f"channel_{wavelength}_nm" for wavelength in _WAVELENGTHS
            )
        )
        category = None
        if moisture_percent is not None:
            category = (
                "BRITTLE"
                if moisture_percent < 6
                else "IDEAL MOISTURE"
                if moisture_percent <= 7.5
                else "NEAR EXCESSIVE"
            )

        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    if not is_good_classification:
                        cursor.execute(
                            """
                            DELETE FROM moisture_results
                            WHERE bean_id = %s
                            """,
                            (bean_id,),
                        )
                    if classification:
                        cursor.execute(
                            """
                            INSERT INTO nir_results
                              (bean_id, classification, confidence, model_file)
                            VALUES (%s,%s,%s,%s)
                            ON DUPLICATE KEY UPDATE
                              classification = VALUES(classification),
                              confidence = VALUES(confidence),
                              model_file = VALUES(model_file)
                            """,
                            (
                                bean_id,
                                classification,
                                confidence,
                                classifier_model_file,
                            ),
                        )
                    for scan_number, scan in enumerate(scans, start=1):
                        cursor.execute(
                            f"""
                            INSERT INTO nir_scans
                              (bean_id, scan_number, {columns})
                            VALUES ({placeholders})
                            ON DUPLICATE KEY UPDATE {updates}
                            """,
                            (bean_id, scan_number, *scan),
                        )
                    if moisture_percent is not None and category is not None:
                        cursor.execute(
                            """
                            INSERT INTO moisture_results
                              (bean_id, moisture_percent, moisture_category,
                               model_file)
                            VALUES (%s,%s,%s,%s)
                            ON DUPLICATE KEY UPDATE
                              moisture_percent = VALUES(moisture_percent),
                              moisture_category = VALUES(moisture_category),
                              model_file = VALUES(model_file)
                            """,
                            (
                                bean_id,
                                round(moisture_percent, 3),
                                category,
                                moisture_model_file,
                            ),
                        )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save NIR sample results: {exc}")
            return False

    def save_moisture(
        self,
        bean_id: int,
        moisture_percent: float,
        model_file: str | None,
    ) -> bool:
        category = (
            "BRITTLE"
            if moisture_percent < 6
            else "IDEAL MOISTURE"
            if moisture_percent <= 7.5
            else "NEAR EXCESSIVE"
        )
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO moisture_results
                          (bean_id, moisture_percent, moisture_category,
                           model_file)
                        VALUES (%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE
                          moisture_percent = VALUES(moisture_percent),
                          moisture_category = VALUES(moisture_category),
                          model_file = VALUES(model_file)
                        """,
                        (
                            bean_id,
                            round(moisture_percent, 3),
                            category,
                            model_file,
                        ),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save moisture result: {exc}")
            return False

    def save_sorting(
        self,
        bean_id: int,
        decision: str,
        sent: bool,
    ) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO sorting_results
                          (bean_id, sorting_decision, sorting_status)
                        VALUES (%s,%s,%s)
                        ON DUPLICATE KEY UPDATE
                          sorting_decision = VALUES(sorting_decision),
                          sorting_status = VALUES(sorting_status)
                        """,
                        (bean_id, decision, "SENT" if sent else "FAILED"),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save sorting result: {exc}")
            return False

    def finalize_batch(
        self,
        batch_id: int,
        item_count: int,
        good_count: int,
        bad_count: int,
        foreign_count: int,
        weight_grams: float,
        good_weight_grams: float,
        average_moisture: float | None,
        total_price: float,
        pns_item_count: int,
        pns_grade: str,
        pns_score: int | float | None,
    ) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        SELECT AVG(m.moisture_percent)
                        FROM moisture_results AS m
                        JOIN beans AS b ON b.bean_id = m.bean_id
                        WHERE b.batch_id = %s
                        """,
                        (batch_id,),
                    )
                    moisture_row = cursor.fetchone()
                    stored_average_moisture = (
                        moisture_row[0]
                        if moisture_row is not None
                        and moisture_row[0] is not None
                        else average_moisture
                    )
                    ratio = (
                        Decimal(pns_item_count) / Decimal(str(weight_grams))
                        if weight_grams > 0
                        else None
                    )
                    cursor.execute(
                        """
                        UPDATE batches
                        SET status = 'COMPLETED',
                            completed_at = CURRENT_TIMESTAMP(3),
                            total_weight_grams = %s,
                            good_weight_grams = %s,
                            item_count = %s,
                            good_bean_count = %s,
                            bad_bean_count = %s,
                            foreign_object_count = %s,
                            average_moisture_percent = %s,
                            total_price = %s
                        WHERE batch_id = %s
                        """,
                        (
                            round(weight_grams, 3),
                            round(good_weight_grams, 3),
                            item_count,
                            good_count,
                            bad_count,
                            foreign_count,
                            (
                                round(float(stored_average_moisture), 3)
                                if stored_average_moisture is not None
                                else None
                            ),
                            round(total_price, 2),
                            batch_id,
                        ),
                    )
                    if cursor.rowcount == 0:
                        raise ValueError(f"Batch {batch_id} was not found.")
                    if ratio is not None:
                        cursor.execute(
                            """
                            INSERT INTO batch_grades
                              (batch_id, item_count, weight_grams,
                               count_to_weight_ratio, pns_grade, pns_score)
                            VALUES (%s,%s,%s,%s,%s,%s)
                            ON DUPLICATE KEY UPDATE
                              item_count = VALUES(item_count),
                              weight_grams = VALUES(weight_grams),
                              count_to_weight_ratio =
                                VALUES(count_to_weight_ratio),
                              pns_grade = VALUES(pns_grade),
                              pns_score = VALUES(pns_score),
                              calculated_at = CURRENT_TIMESTAMP(3)
                            """,
                            (
                                batch_id,
                                pns_item_count,
                                round(weight_grams, 3),
                                float(ratio),
                                pns_grade or None,
                                pns_score,
                            ),
                        )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not finalize database batch: {exc}")
            return False

    def discard_batch(self, batch_id: int) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        DELETE FROM sorting_results
                        WHERE bean_id IN (
                            SELECT bean_id FROM beans WHERE batch_id = %s
                        )
                        """,
                        (batch_id,),
                    )
                    cursor.execute(
                        """
                        DELETE FROM moisture_results
                        WHERE bean_id IN (
                            SELECT bean_id FROM beans WHERE batch_id = %s
                        )
                        """,
                        (batch_id,),
                    )
                    cursor.execute(
                        """
                        DELETE FROM nir_results
                        WHERE bean_id IN (
                            SELECT bean_id FROM beans WHERE batch_id = %s
                        )
                        """,
                        (batch_id,),
                    )
                    cursor.execute(
                        """
                        DELETE FROM nir_scans
                        WHERE bean_id IN (
                            SELECT bean_id FROM beans WHERE batch_id = %s
                        )
                        """,
                        (batch_id,),
                    )
                    cursor.execute(
                        """
                        DELETE FROM camera_classifications
                        WHERE bean_id IN (
                            SELECT bean_id FROM beans WHERE batch_id = %s
                        )
                        """,
                        (batch_id,),
                    )
                    cursor.execute(
                        "DELETE FROM beans WHERE batch_id = %s",
                        (batch_id,),
                    )
                    cursor.execute(
                        "DELETE FROM pricing_snapshots WHERE batch_id = %s",
                        (batch_id,),
                    )
                    cursor.execute(
                        "DELETE FROM batch_grades WHERE batch_id = %s",
                        (batch_id,),
                    )
                    cursor.execute(
                        "DELETE FROM weight_readings WHERE batch_id = %s",
                        (batch_id,),
                    )
                    cursor.execute(
                        "UPDATE system_events SET batch_id = NULL WHERE batch_id = %s",
                        (batch_id,),
                    )
                    cursor.execute(
                        "DELETE FROM batches WHERE batch_id = %s",
                        (batch_id,),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not discard database batch: {exc}")
            return False

    def log_event(
        self,
        message: str,
        *,
        batch_id: int | None = None,
        event_type: str = "SYSTEM",
        severity: str = "INFO",
    ) -> bool:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        INSERT INTO system_events
                          (batch_id, event_type, severity, message)
                        VALUES (%s,%s,%s,%s)
                        """,
                        (batch_id, event_type, severity, message[:4000]),
                    )
                    connection.commit()
                    self._clear_error()
                    return True
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not save system event: {exc}")
            return False

    def get_batches(self) -> list[dict[str, Any]]:
        try:
            with self.connection() as connection:
                lock_cursor = connection.cursor()
                lock_acquired = False
                history_cursor = None
                try:
                    lock_cursor.execute(
                        "SELECT GET_LOCK(%s, %s)",
                        ("phenocoater_batch_number", 10),
                    )
                    lock_row = lock_cursor.fetchone()
                    if lock_row is None or lock_row[0] != 1:
                        raise RuntimeError(
                            "Could not acquire the batch-number lock."
                        )
                    lock_acquired = True
                    _, numbers_changed = (
                        self._ensure_continuous_batch_numbers(lock_cursor)
                    )
                    if numbers_changed:
                        connection.commit()

                    history_cursor = connection.cursor(dictionary=True)
                    history_cursor.execute(
                        """
                        SELECT b.batch_id, b.batch_number, b.status,
                               b.started_at, b.completed_at,
                               b.total_weight_grams, b.good_weight_grams,
                               b.item_count, b.good_bean_count,
                               b.bad_bean_count, b.foreign_object_count,
                               b.average_moisture_percent, b.total_price,
                               g.pns_grade, g.pns_score,
                               p.base_price_per_kg
                        FROM batches AS b
                        LEFT JOIN batch_grades AS g
                          ON g.batch_id = b.batch_id
                        LEFT JOIN pricing_snapshots AS p
                          ON p.batch_id = b.batch_id
                        WHERE b.status <> 'ACTIVE'
                          AND (
                            b.item_count > 0
                            OR b.good_bean_count > 0
                            OR b.bad_bean_count > 0
                            OR b.foreign_object_count > 0
                          )
                        ORDER BY b.started_at DESC, b.batch_id DESC
                        """
                    )
                    rows = list(history_cursor.fetchall())
                    self._clear_error()
                    return rows
                finally:
                    if lock_acquired:
                        lock_cursor.execute(
                            "SELECT RELEASE_LOCK(%s)",
                            ("phenocoater_batch_number",),
                        )
                        lock_cursor.fetchone()
                    if history_cursor is not None:
                        self._close_cursor(history_cursor)
                    self._close_cursor(lock_cursor)
        except Exception as exc:
            self._record_error(f"Could not retrieve batch history: {exc}")
            return []

    def get_processed_batches(self) -> list[dict[str, Any]]:
        try:
            with self.connection() as connection:
                cursor = connection.cursor(dictionary=True)
                try:
                    cursor.execute(
                        """
                        SELECT b.batch_id, b.batch_number,
                               b.completed_at, b.started_at
                        FROM batches AS b
                        WHERE b.status <> 'ACTIVE'
                          AND (
                            b.item_count > 0
                            OR b.good_bean_count > 0
                            OR b.bad_bean_count > 0
                            OR b.foreign_object_count > 0
                          )
                        ORDER BY b.batch_number DESC
                        """
                    )
                    rows = list(cursor.fetchall())
                    self._clear_error()
                    return rows
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not retrieve processed batches: {exc}")
            return []

    def get_defect_counts_for_batch(
        self,
        batch_id: int,
    ) -> dict[str, int]:
        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        """
                        SELECT CASE
                                 WHEN UPPER(c.quality) = 'GOOD'
                                   AND UPPER(nir.classification) = 'SLATTY'
                                 THEN 'SLATY'
                                 WHEN UPPER(c.quality) = 'GOOD'
                                   AND UPPER(nir.classification)
                                     IN ('MOLDY', 'SLATY')
                                 THEN UPPER(nir.classification)
                                 ELSE UPPER(c.quality)
                               END AS final_quality,
                               COUNT(*)
                        FROM batches AS b
                        JOIN beans AS bean ON bean.batch_id = b.batch_id
                        JOIN camera_classifications AS c
                          ON c.bean_id = bean.bean_id
                        LEFT JOIN nir_results AS nir
                          ON nir.bean_id = bean.bean_id
                        WHERE b.status <> 'ACTIVE'
                          AND b.batch_id = %s
                        GROUP BY final_quality
                        """,
                        (batch_id,),
                    )
                    counts = {
                        str(quality).strip().upper(): int(count)
                        for quality, count in cursor.fetchall()
                    }
                    self._clear_error()
                    return counts
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(
                f"Could not retrieve defects for batch {batch_id}: {exc}"
            )
            return {}

    def get_batch_totals(
        self,
        started_after: Any | None = None,
        started_before: Any | None = None,
    ) -> dict[str, Any]:
        conditions = ["b.status <> 'ACTIVE'"]
        parameters: list[Any] = []
        if started_after is not None:
            conditions.append("b.started_at >= %s")
            parameters.append(started_after)
        if started_before is not None:
            conditions.append("b.started_at < %s")
            parameters.append(started_before)

        try:
            with self.connection() as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        f"""
                        SELECT COALESCE(SUM(
                                   CASE
                                     WHEN b.item_count > 0
                                       OR b.good_bean_count > 0
                                       OR b.bad_bean_count > 0
                                       OR b.foreign_object_count > 0
                                     THEN 1
                                     ELSE 0
                                   END
                               ), 0),
                               COALESCE(SUM(b.item_count), 0),
                               COALESCE(SUM(b.good_bean_count), 0),
                               COALESCE(SUM(b.bad_bean_count), 0),
                               COALESCE(SUM(b.foreign_object_count), 0),
                               COALESCE(SUM(b.total_weight_grams), 0),
                               COALESCE(SUM(b.total_price), 0)
                        FROM batches AS b
                        WHERE {" AND ".join(conditions)}
                        """,
                        tuple(parameters),
                    )
                    row = cursor.fetchone()
                    if row is None:
                        raise RuntimeError(
                            "The database returned no batch totals."
                        )
                    totals = {
                        "batch_count": int(row[0] or 0),
                        "item_count": int(row[1] or 0),
                        "good_count": int(row[2] or 0),
                        "bad_count": int(row[3] or 0),
                        "foreign_count": int(row[4] or 0),
                        "weight_grams": float(row[5] or 0),
                        "total_value": float(row[6] or 0),
                    }
                    cursor.execute(
                        f"""
                        SELECT CASE
                                 WHEN UPPER(c.quality) = 'GOOD'
                                   AND UPPER(nir.classification) = 'SLATTY'
                                 THEN 'SLATY'
                                 WHEN UPPER(c.quality) = 'GOOD'
                                   AND UPPER(nir.classification)
                                     IN ('MOLDY', 'SLATY')
                                 THEN UPPER(nir.classification)
                                 ELSE UPPER(c.quality)
                               END AS final_quality,
                               COUNT(*)
                        FROM batches AS b
                        JOIN beans AS bean ON bean.batch_id = b.batch_id
                        JOIN camera_classifications AS c
                          ON c.bean_id = bean.bean_id
                        LEFT JOIN nir_results AS nir
                          ON nir.bean_id = bean.bean_id
                        WHERE {" AND ".join(conditions)}
                        GROUP BY final_quality
                        """,
                        tuple(parameters),
                    )
                    totals["quality_counts"] = {
                        str(quality).strip().upper(): int(count)
                        for quality, count in cursor.fetchall()
                    }
                    cursor.execute(
                        f"""
                        SELECT g.pns_grade, COUNT(*)
                        FROM batches AS b
                        JOIN batch_grades AS g
                          ON g.batch_id = b.batch_id
                        WHERE {" AND ".join(conditions)}
                        GROUP BY g.pns_grade
                        """,
                        tuple(parameters),
                    )
                    pns_grade_counts = {
                        grade: 0 for grade in ("A", "B", "C")
                    }
                    for grade, count in cursor.fetchall():
                        normalized_grade = str(grade or "").strip().upper()
                        if normalized_grade in pns_grade_counts:
                            pns_grade_counts[normalized_grade] = int(count)
                    totals["pns_grade_counts"] = pns_grade_counts
                    self._clear_error()
                    return totals
                finally:
                    self._close_cursor(cursor)
        except Exception as exc:
            self._record_error(f"Could not retrieve batch totals: {exc}")
            return {}

    def get_batch_history_rows(self) -> list[tuple[str, ...]]:
        rows = self.get_batches()
        return [
            (
                f"{int(row.get('batch_number') or 0):04d}",
                str(int(row.get("item_count") or 0)),
                f"{float(row.get('good_weight_grams') or 0):,.2f}",
                str(int(row.get("good_bean_count") or 0)),
                str(int(row.get("bad_bean_count") or 0)),
                (
                    ""
                    if row.get("average_moisture_percent") is None
                    else str(row["average_moisture_percent"])
                ),
                str(row.get("pns_grade") or ""),
                f"₱ {float(row.get('total_price') or 0):,.2f}",
            )
            for row in rows
        ]
