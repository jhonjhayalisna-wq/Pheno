-- PhenoCoater MySQL/MariaDB schema.
-- Safe to import repeatedly; existing records are retained.

CREATE DATABASE IF NOT EXISTS phenocoater
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE phenocoater;

CREATE TABLE IF NOT EXISTS batches (
  batch_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_number INT UNSIGNED NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
  started_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  completed_at TIMESTAMP(3) NULL DEFAULT NULL,
  total_weight_grams DECIMAL(14, 3) NOT NULL DEFAULT 0,
  good_weight_grams DECIMAL(14, 3) NOT NULL DEFAULT 0,
  item_count INT UNSIGNED NOT NULL DEFAULT 0,
  good_bean_count INT UNSIGNED NOT NULL DEFAULT 0,
  bad_bean_count INT UNSIGNED NOT NULL DEFAULT 0,
  foreign_object_count INT UNSIGNED NOT NULL DEFAULT 0,
  average_moisture_percent DECIMAL(8, 3) NULL DEFAULT NULL,
  total_price DECIMAL(14, 2) NOT NULL DEFAULT 0,
  PRIMARY KEY (batch_id),
  UNIQUE KEY uq_batches_batch_number (batch_number),
  KEY idx_batches_started_at (started_at),
  KEY idx_batches_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Preserve prices in databases created before total_price was introduced.
SET @phenocoater_total_price_migration = IF(
  EXISTS (
    SELECT 1
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'batches'
      AND COLUMN_NAME = 'total_value'
  ),
  'ALTER TABLE batches CHANGE COLUMN total_value total_price DECIMAL(14, 2) NOT NULL DEFAULT 0',
  'SELECT 1'
);
PREPARE phenocoater_total_price_statement
  FROM @phenocoater_total_price_migration;
EXECUTE phenocoater_total_price_statement;
DEALLOCATE PREPARE phenocoater_total_price_statement;

CREATE TABLE IF NOT EXISTS beans (
  bean_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id INT UNSIGNED NOT NULL,
  external_bean_id VARCHAR(64) NOT NULL,
  created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  UNIQUE KEY uq_beans_batch_external_id (batch_id, external_bean_id),
  KEY idx_beans_batch_id (batch_id),
  CONSTRAINT fk_beans_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS camera_classifications (
  bean_id INT UNSIGNED NOT NULL,
  quality VARCHAR(64) NOT NULL,
  confidence DECIMAL(8, 6) NULL DEFAULT NULL,
  model_file VARCHAR(1024) NULL DEFAULT NULL,
  classified_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  CONSTRAINT fk_camera_classifications_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS nir_results (
  bean_id INT UNSIGNED NOT NULL,
  classification VARCHAR(64) NOT NULL,
  confidence DECIMAL(8, 6) NULL DEFAULT NULL,
  model_file VARCHAR(1024) NULL DEFAULT NULL,
  classified_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  CONSTRAINT fk_nir_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS moisture_results (
  bean_id INT UNSIGNED NOT NULL,
  moisture_percent DECIMAL(8, 3) NOT NULL,
  moisture_category VARCHAR(32) NOT NULL,
  model_file VARCHAR(1024) NULL DEFAULT NULL,
  measured_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  CONSTRAINT fk_moisture_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS nir_scans (
  bean_id INT UNSIGNED NOT NULL,
  scan_number TINYINT UNSIGNED NOT NULL,
  channel_410_nm DECIMAL(14, 6) NOT NULL,
  channel_435_nm DECIMAL(14, 6) NOT NULL,
  channel_460_nm DECIMAL(14, 6) NOT NULL,
  channel_485_nm DECIMAL(14, 6) NOT NULL,
  channel_510_nm DECIMAL(14, 6) NOT NULL,
  channel_535_nm DECIMAL(14, 6) NOT NULL,
  channel_560_nm DECIMAL(14, 6) NOT NULL,
  channel_585_nm DECIMAL(14, 6) NOT NULL,
  channel_610_nm DECIMAL(14, 6) NOT NULL,
  channel_645_nm DECIMAL(14, 6) NOT NULL,
  channel_680_nm DECIMAL(14, 6) NOT NULL,
  channel_705_nm DECIMAL(14, 6) NOT NULL,
  channel_730_nm DECIMAL(14, 6) NOT NULL,
  channel_760_nm DECIMAL(14, 6) NOT NULL,
  channel_810_nm DECIMAL(14, 6) NOT NULL,
  channel_860_nm DECIMAL(14, 6) NOT NULL,
  channel_900_nm DECIMAL(14, 6) NOT NULL,
  channel_940_nm DECIMAL(14, 6) NOT NULL,
  scanned_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id, scan_number),
  CONSTRAINT chk_nir_scans_scan_number CHECK (scan_number BETWEEN 1 AND 3),
  CONSTRAINT fk_nir_scans_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sorting_results (
  bean_id INT UNSIGNED NOT NULL,
  sorting_decision VARCHAR(64) NOT NULL,
  sorting_status VARCHAR(16) NOT NULL,
  sorted_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (bean_id),
  CONSTRAINT fk_sorting_results_bean
    FOREIGN KEY (bean_id) REFERENCES beans (bean_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS weight_readings (
  weight_reading_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id INT UNSIGNED NULL DEFAULT NULL,
  weight_grams DECIMAL(14, 3) NOT NULL,
  measured_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (weight_reading_id),
  KEY idx_weight_readings_batch_id (batch_id),
  KEY idx_weight_readings_measured_at (measured_at),
  CONSTRAINT fk_weight_readings_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS batch_grades (
  batch_id INT UNSIGNED NOT NULL,
  item_count INT UNSIGNED NOT NULL,
  weight_grams DECIMAL(14, 3) NOT NULL,
  count_to_weight_ratio DECIMAL(14, 6) NOT NULL,
  pns_grade VARCHAR(16) NULL DEFAULT NULL,
  pns_score DECIMAL(8, 3) NULL DEFAULT NULL,
  calculated_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (batch_id),
  CONSTRAINT fk_batch_grades_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS pricing_snapshots (
  batch_id INT UNSIGNED NOT NULL,
  base_price_per_kg DECIMAL(14, 2) NOT NULL,
  moisture_score_a DECIMAL(8, 3) NOT NULL,
  moisture_score_b DECIMAL(8, 3) NOT NULL,
  moisture_score_c DECIMAL(8, 3) NOT NULL,
  pns_score_a DECIMAL(8, 3) NOT NULL,
  pns_score_b DECIMAL(8, 3) NOT NULL,
  pns_score_c DECIMAL(8, 3) NOT NULL,
  moisture_effect_percent TINYINT UNSIGNED NOT NULL,
  saved_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
    ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (batch_id),
  CONSTRAINT fk_pricing_snapshots_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS system_events (
  system_event_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  batch_id INT UNSIGNED NULL DEFAULT NULL,
  event_type VARCHAR(32) NOT NULL DEFAULT 'SYSTEM',
  severity VARCHAR(16) NOT NULL DEFAULT 'INFO',
  message VARCHAR(4000) NOT NULL,
  created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (system_event_id),
  KEY idx_system_events_batch_id (batch_id),
  KEY idx_system_events_created_at (created_at),
  CONSTRAINT fk_system_events_batch
    FOREIGN KEY (batch_id) REFERENCES batches (batch_id)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
