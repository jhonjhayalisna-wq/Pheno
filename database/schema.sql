CREATE DATABASE IF NOT EXISTS phenocoater
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE phenocoater;

CREATE TABLE IF NOT EXISTS batches (
  batch_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_number INT UNSIGNED NOT NULL,
  status ENUM('ACTIVE', 'COMPLETED', 'STOPPED', 'ERROR')
    NOT NULL DEFAULT 'ACTIVE',
  started_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  completed_at TIMESTAMP(3) NULL,
  total_weight_grams DECIMAL(12, 3) NOT NULL DEFAULT 0,
  good_weight_grams DECIMAL(12, 3) NOT NULL DEFAULT 0,
  item_count INT UNSIGNED NOT NULL DEFAULT 0,
  good_bean_count INT UNSIGNED NOT NULL DEFAULT 0,
  bad_bean_count INT UNSIGNED NOT NULL DEFAULT 0,
  foreign_object_count INT UNSIGNED NOT NULL DEFAULT 0,
  average_moisture_percent DECIMAL(7, 3) NULL,
  total_price DECIMAL(14, 2) NOT NULL DEFAULT 0,
  PRIMARY KEY (batch_id),
  KEY idx_batches_status_started (status, started_at),
  KEY idx_batches_number_started (batch_number, started_at)
) ENGINE=InnoDB;

-- Preserve saved per-batch prices when upgrading the former total_value field.
SET @batch_total_price_exists = (
  SELECT COUNT(*)
  FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'batches'
    AND column_name = 'total_price'
);
SET @batch_legacy_total_value_exists = (
  SELECT COUNT(*)
  FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'batches'
    AND column_name = 'total_value'
);
SET @batch_total_price_migration_sql =
  IF(
    @batch_total_price_exists = 0,
    IF(
      @batch_legacy_total_value_exists = 1,
      'ALTER TABLE batches CHANGE COLUMN total_value total_price DECIMAL(14, 2) NOT NULL DEFAULT 0',
      'ALTER TABLE batches ADD COLUMN total_price DECIMAL(14, 2) NOT NULL DEFAULT 0'
    ),
    'SELECT 1'
  );
PREPARE batch_total_price_migration_stmt
  FROM @batch_total_price_migration_sql;
EXECUTE batch_total_price_migration_stmt;
DEALLOCATE PREPARE batch_total_price_migration_stmt;

-- Normalize existing batch numbers in database creation order.
UPDATE batches AS b
JOIN (
  SELECT
    batch_id,
    ROW_NUMBER() OVER (ORDER BY batch_id) AS expected_batch_number
  FROM batches
) AS numbered
  ON numbered.batch_id = b.batch_id
SET b.batch_number = numbered.expected_batch_number;

-- Add the unique constraint when it is not already present.
SET @batch_number_unique_exists = (
  SELECT COUNT(*)
  FROM information_schema.statistics
  WHERE table_schema = DATABASE()
    AND table_name = 'batches'
    AND index_name = 'uq_batches_batch_number'
);
SET @batch_number_unique_sql =
  IF(
    @batch_number_unique_exists = 0,
    'ALTER TABLE batches ADD UNIQUE KEY uq_batches_batch_number (batch_number)',
    'SELECT 1'
  );
PREPARE batch_number_unique_stmt FROM @batch_number_unique_sql;
EXECUTE batch_number_unique_stmt;
DEALLOCATE PREPARE batch_number_unique_stmt;

CREATE TABLE IF NOT EXISTS pricing_snapshots (
  batch_id BIGINT UNSIGNED NOT NULL,
  base_price_per_kg DECIMAL(12, 2) NOT NULL,
  moisture_score_a DECIMAL(7, 2) NOT NULL,
  moisture_score_b DECIMAL(7, 2) NOT NULL,
  moisture_score_c DECIMAL(7, 2) NOT NULL,
  pns_score_a DECIMAL(7, 2) NOT NULL,
  pns_score_b DECIMAL(7, 2) NOT NULL,
  pns_score_c DECIMAL(7, 2) NOT NULL,
  moisture_effect_percent TINYINT UNSIGNED NOT NULL,
  saved_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (batch_id),
  CONSTRAINT fk_pricing_snapshots_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS beans (
  bean_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id BIGINT UNSIGNED NOT NULL,
  external_bean_id VARCHAR(32) NOT NULL,
  detected_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  UNIQUE KEY uq_beans_batch_external (batch_id, external_bean_id),
  KEY idx_beans_external_id (external_bean_id),
  CONSTRAINT fk_beans_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS camera_classifications (
  classification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  bean_id BIGINT UNSIGNED NOT NULL,
  quality VARCHAR(40) NOT NULL,
  confidence DECIMAL(8, 6) NULL,
  model_file VARCHAR(1024) NULL,
  classified_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (classification_id),
  UNIQUE KEY uq_camera_classification_bean (bean_id),
  CONSTRAINT fk_camera_classifications_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS nir_scans (
  nir_scan_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  bean_id BIGINT UNSIGNED NOT NULL,
  scan_number TINYINT UNSIGNED NOT NULL,
  channel_410_nm DECIMAL(16, 7) NOT NULL,
  channel_435_nm DECIMAL(16, 7) NOT NULL,
  channel_460_nm DECIMAL(16, 7) NOT NULL,
  channel_485_nm DECIMAL(16, 7) NOT NULL,
  channel_510_nm DECIMAL(16, 7) NOT NULL,
  channel_535_nm DECIMAL(16, 7) NOT NULL,
  channel_560_nm DECIMAL(16, 7) NOT NULL,
  channel_585_nm DECIMAL(16, 7) NOT NULL,
  channel_610_nm DECIMAL(16, 7) NOT NULL,
  channel_645_nm DECIMAL(16, 7) NOT NULL,
  channel_680_nm DECIMAL(16, 7) NOT NULL,
  channel_705_nm DECIMAL(16, 7) NOT NULL,
  channel_730_nm DECIMAL(16, 7) NOT NULL,
  channel_760_nm DECIMAL(16, 7) NOT NULL,
  channel_810_nm DECIMAL(16, 7) NOT NULL,
  channel_860_nm DECIMAL(16, 7) NOT NULL,
  channel_900_nm DECIMAL(16, 7) NOT NULL,
  channel_940_nm DECIMAL(16, 7) NOT NULL,
  scanned_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (nir_scan_id),
  UNIQUE KEY uq_nir_scans_bean_number (bean_id, scan_number),
  CONSTRAINT chk_nir_scan_number CHECK (scan_number BETWEEN 1 AND 3),
  CONSTRAINT fk_nir_scans_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS nir_results (
  nir_result_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  bean_id BIGINT UNSIGNED NOT NULL,
  classification VARCHAR(40) NOT NULL,
  confidence DECIMAL(8, 6) NULL,
  model_file VARCHAR(1024) NULL,
  classified_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (nir_result_id),
  UNIQUE KEY uq_nir_results_bean (bean_id),
  CONSTRAINT fk_nir_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS moisture_results (
  moisture_result_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  bean_id BIGINT UNSIGNED NOT NULL,
  moisture_percent DECIMAL(7, 3) NOT NULL,
  moisture_category ENUM('BRITTLE', 'IDEAL MOISTURE', 'NEAR EXCESSIVE')
    NOT NULL,
  model_file VARCHAR(1024) NULL,
  estimated_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (moisture_result_id),
  UNIQUE KEY uq_moisture_results_bean (bean_id),
  CONSTRAINT fk_moisture_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sorting_results (
  sorting_result_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  bean_id BIGINT UNSIGNED NOT NULL,
  sorting_decision ENUM('GOOD', 'NOT_GOOD', 'UNDEFINED') NOT NULL,
  sorting_status ENUM('SENT', 'FAILED') NOT NULL,
  sorted_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (sorting_result_id),
  UNIQUE KEY uq_sorting_results_bean (bean_id),
  CONSTRAINT fk_sorting_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS weight_readings (
  weight_reading_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id BIGINT UNSIGNED NULL,
  weight_grams DECIMAL(12, 3) NOT NULL,
  measured_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (weight_reading_id),
  KEY idx_weight_readings_batch_time (batch_id, measured_at),
  CONSTRAINT fk_weight_readings_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS batch_grades (
  batch_id BIGINT UNSIGNED NOT NULL,
  item_count INT UNSIGNED NOT NULL,
  weight_grams DECIMAL(12, 3) NOT NULL,
  count_to_weight_ratio DECIMAL(20, 8) NOT NULL,
  pns_grade ENUM('A', 'B', 'C') NULL,
  pns_score DECIMAL(7, 2) NULL,
  calculated_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (batch_id),
  CONSTRAINT fk_batch_grades_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS system_events (
  event_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id BIGINT UNSIGNED NULL,
  event_type VARCHAR(40) NOT NULL DEFAULT 'SYSTEM',
  severity ENUM('INFO', 'WARNING', 'ERROR') NOT NULL DEFAULT 'INFO',
  message VARCHAR(4000) NOT NULL,
  created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (event_id),
  KEY idx_system_events_batch_time (batch_id, created_at),
  KEY idx_system_events_severity_time (severity, created_at),
  CONSTRAINT fk_system_events_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;