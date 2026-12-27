-- Minimal crawler tables needed to read race list, detail, odds, and results.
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
  `meeting_id` BIGINT UNSIGNED NULL,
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
  `grade_number` TINYINT UNSIGNED NULL,
  `subtitle` VARCHAR(255) NULL,
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `closed_at_utc` DATETIME(6) NULL,
  `title` VARCHAR(255) NULL,
  `distance_m` SMALLINT UNSIGNED NULL,
  PRIMARY KEY (race_id, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `race_entries` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  PRIMARY KEY (race_id, entry_number),
  CHECK (entry_number BETWEEN 1 AND 6),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `entry_programs` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `racer_number` SMALLINT UNSIGNED NULL,
  `racer_name` VARCHAR(80) NULL,
  `rank_label` VARCHAR(32) NULL,
  `branch_label` VARCHAR(32) NULL,
  `age` TINYINT UNSIGNED NULL,
  `weight_kg` DECIMAL(5,2) NULL,
  `flying_count` TINYINT UNSIGNED NULL,
  `late_count` TINYINT UNSIGNED NULL,
  `national_win_rate` DECIMAL(5,2) NULL,
  `national_top_2_percent` DECIMAL(5,2) NULL,
  `national_top_3_percent` DECIMAL(5,2) NULL,
  `local_win_rate` DECIMAL(5,2) NULL,
  `local_top_2_percent` DECIMAL(5,2) NULL,
  `local_top_3_percent` DECIMAL(5,2) NULL,
  `motor_number` SMALLINT UNSIGNED NULL,
  `motor_top_2_percent` DECIMAL(5,2) NULL,
  `motor_top_3_percent` DECIMAL(5,2) NULL,
  `boat_number` SMALLINT UNSIGNED NULL,
  `boat_top_2_percent` DECIMAL(5,2) NULL,
  `boat_top_3_percent` DECIMAL(5,2) NULL,
  `average_st` DECIMAL(5,3) NULL,
  PRIMARY KEY (race_id, entry_number, fetch_id),
  FOREIGN KEY (race_id, entry_number) REFERENCES race_entries (race_id, entry_number),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `entry_previews` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `exhibition_course` TINYINT UNSIGNED NULL,
  `exhibition_st` DECIMAL(5,3) NULL,
  `weight_kg` DECIMAL(5,2) NULL,
  `weight_adjustment_kg` DECIMAL(5,2) NULL,
  `tilt_deg` DECIMAL(4,2) NULL,
  `parts_changed_count` SMALLINT UNSIGNED NULL,
  `exhibition_time_sec` DECIMAL(6,3) NULL,
  PRIMARY KEY (race_id, entry_number, fetch_id),
  FOREIGN KEY (race_id, entry_number) REFERENCES race_entries (race_id, entry_number),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `race_weather` (
  `relative_wind_direction` VARCHAR(32) NULL,
  `weather_label` VARCHAR(32) NULL,
  `air_temperature_c` DECIMAL(5,2) NULL,
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `phase` VARCHAR(8) NOT NULL,
  `wind_speed_mps` SMALLINT UNSIGNED NULL,
  `wave_height_cm` SMALLINT UNSIGNED NULL,
  `water_temperature_c` DECIMAL(5,2) NULL,
  PRIMARY KEY (race_id, phase, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `race_conditions` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `is_fixed_entry` BOOLEAN NULL,
  `has_stabilizer` BOOLEAN NULL,
  `is_cancelled` BOOLEAN NULL,
  `withdrawn_entries` JSON NULL,
  PRIMARY KEY (race_id, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `odds_snapshots` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `source_updated_at_utc` DATETIME(6) NULL,
  `is_closing` BOOLEAN NULL,
  `page_kind` VARCHAR(16) NOT NULL DEFAULT 'odds3t',
  PRIMARY KEY (race_id, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `trifecta_odds` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `first_entry` TINYINT UNSIGNED NOT NULL,
  `second_entry` TINYINT UNSIGNED NOT NULL,
  `third_entry` TINYINT UNSIGNED NOT NULL,
  `odds` DECIMAL(10,2) NULL,
  PRIMARY KEY (race_id, fetch_id, first_entry, second_entry, third_entry),
  CHECK (first_entry <> second_entry AND second_entry <> third_entry AND first_entry <> third_entry),
  FOREIGN KEY (race_id, fetch_id) REFERENCES odds_snapshots (race_id, fetch_id),
  FOREIGN KEY (race_id, first_entry) REFERENCES race_entries (race_id, entry_number),
  FOREIGN KEY (race_id, second_entry) REFERENCES race_entries (race_id, entry_number),
  FOREIGN KEY (race_id, third_entry) REFERENCES race_entries (race_id, entry_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `race_results` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `technique_label` VARCHAR(32) NULL,
  `refund_entries` JSON NULL,
  `result_status` VARCHAR(24) NULL,
  PRIMARY KEY (race_id, fetch_id),
  FOREIGN KEY (fetch_id) REFERENCES source_fetches (id),
  FOREIGN KEY (race_id) REFERENCES races (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `entry_results` (
  `racer_number` SMALLINT UNSIGNED NULL,
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `actual_course` TINYINT UNSIGNED NULL,
  `actual_st` DECIMAL(5,3) NULL,
  `race_time_sec` DECIMAL(8,3) NULL,
  `place_code` TINYINT UNSIGNED NULL,
  `place_label` VARCHAR(32) NULL,
  PRIMARY KEY (race_id, entry_number, fetch_id),
  FOREIGN KEY (race_id, fetch_id) REFERENCES race_results (race_id, fetch_id),
  FOREIGN KEY (race_id, entry_number) REFERENCES race_entries (race_id, entry_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `payouts` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `bet_type` VARCHAR(24) NOT NULL,
  `item_index` SMALLINT UNSIGNED NOT NULL,
  `combination` VARCHAR(16) NULL,
  `amount_yen` INT UNSIGNED NULL,
  `popularity` SMALLINT UNSIGNED NULL,
  PRIMARY KEY (race_id, fetch_id, bet_type, item_index),
  FOREIGN KEY (race_id, fetch_id) REFERENCES race_results (race_id, fetch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `original_exhibitions` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `lap_time_sec` DECIMAL(6,3) NULL,
  `half_lap_time_sec` DECIMAL(6,3) NULL,
  `turn_time_sec` DECIMAL(6,3) NULL,
  `straight_time_sec` DECIMAL(6,3) NULL,
  `exhibition_rating` DECIMAL(4,1) NULL,
  `exhibition_rating_mark` VARCHAR(8) NULL,
  `rating_max` TINYINT UNSIGNED NULL,
  `start_type` CHAR(1) NULL,
  PRIMARY KEY (race_id, entry_number, fetch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `entry_motor_ratings` (
  `race_id` BIGINT UNSIGNED NOT NULL,
  `entry_number` TINYINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `motor_rating` VARCHAR(32) NULL,
  `acceleration_rating` VARCHAR(32) NULL,
  `straight_rating` VARCHAR(32) NULL,
  `turn_rating` VARCHAR(32) NULL,
  `acceleration_turn_rating` VARCHAR(32) NULL,
  `approach_rating` VARCHAR(32) NULL,
  `pit_exit_rating` VARCHAR(32) NULL,
  PRIMARY KEY (race_id, entry_number, fetch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `racer_comments` (
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `item_index` SMALLINT UNSIGNED NOT NULL,
  `stadium_number` TINYINT UNSIGNED NOT NULL,
  `racer_number` SMALLINT UNSIGNED NOT NULL,
  `race_id` BIGINT UNSIGNED NULL,
  `published_at_utc` DATETIME(6) NULL,
  `comment_type` VARCHAR(16) NOT NULL,
  `body` TEXT NOT NULL,
  `meeting_id` BIGINT UNSIGNED NULL,
  `page_date` DATE NULL,
  PRIMARY KEY (fetch_id, item_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `pre_inspections` (
  `meeting_id` BIGINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `racer_number` SMALLINT UNSIGNED NOT NULL,
  `motor_number` SMALLINT UNSIGNED NULL,
  `boat_number` SMALLINT UNSIGNED NULL,
  `time_sec` DECIMAL(6,3) NULL,
  PRIMARY KEY (meeting_id, racer_number, fetch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `meeting_standings` (
  `meeting_id` BIGINT UNSIGNED NOT NULL,
  `racer_number` SMALLINT UNSIGNED NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `ranking` SMALLINT UNSIGNED NULL,
  `score_rate` DECIMAL(7,3) NULL,
  `points` SMALLINT NULL,
  `penalty_points` SMALLINT NULL,
  `remarks` TEXT NULL,
  `stage_index` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `stage_label` VARCHAR(255) NULL,
  PRIMARY KEY (meeting_id, racer_number, fetch_id, stage_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE tide_observations (
  stadium_number INT, fetch_id BIGINT, station_code VARCHAR(24), tide_kind VARCHAR(16),
  target_at_utc DATETIME, height_cm DECIMAL(8,2), datum VARCHAR(100)
);
