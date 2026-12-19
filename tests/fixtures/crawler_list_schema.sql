-- Minimal crawler tables needed to read GET /api/v1/races.
-- Applied only to a dedicated test schema, never to the shared collector DB.

SET NAMES utf8mb4;

CREATE TABLE `source_fetches` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `source_kind` VARCHAR(32) NOT NULL,
  `source_url` TEXT NOT NULL,
  `fetched_at_utc` DATETIME(6) NOT NULL,
  `available_at_utc` DATETIME(6) NULL,
  `raw_path` VARCHAR(512) COLLATE utf8mb4_bin NOT NULL,
  `body_sha256` BINARY(32) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_source_fetches_raw_path (raw_path)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `stadiums` (
  `stadium_number` TINYINT UNSIGNED NOT NULL,
  `name` VARCHAR(32) NOT NULL,
  PRIMARY KEY (stadium_number),
  CHECK (stadium_number BETWEEN 1 AND 24)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `races` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `race_date` DATE NOT NULL,
  `stadium_number` TINYINT UNSIGNED NOT NULL,
  `race_number` TINYINT UNSIGNED NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (race_date, stadium_number, race_number),
  CHECK (race_number BETWEEN 1 AND 12),
  FOREIGN KEY (stadium_number) REFERENCES stadiums (stadium_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `race_programs` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `closed_at_utc` DATETIME(6) NULL,
  `title` VARCHAR(255) NULL,
  `distance_m` SMALLINT UNSIGNED NULL,
  PRIMARY KEY (race_id, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
