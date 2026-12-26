"""Prediction, analysis, and evidence reads that tolerate missing tables."""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_TABLE_EXISTS_SQL = """
SELECT 1
FROM information_schema.tables
WHERE table_schema = DATABASE()
  AND table_name = :table_name
LIMIT 1
"""

_LATEST_PREDICTION_SQL = """
SELECT
    ranked.prediction_id,
    ranked.race_id,
    ranked.run_id,
    ranked.prediction_at_utc,
    ranked.published_at_utc,
    ranked.closed_at_utc
FROM (
    SELECT
        p.prediction_id,
        p.race_id,
        p.run_id,
        p.prediction_at_utc,
        p.published_at_utc,
        p.closed_at_utc,
        ROW_NUMBER() OVER (
            ORDER BY p.prediction_at_utc DESC, p.published_at_utc DESC, p.prediction_id DESC
        ) AS version_rank
    FROM prediction_sets AS p
    WHERE p.race_id = :race_id
      AND p.mode = 'live'
      AND p.published_at_utc IS NOT NULL
      AND p.published_at_utc <= :as_of_utc
      AND (:run_id IS NULL OR p.run_id = :run_id)
) AS ranked
WHERE ranked.version_rank = 1
"""

_PREDICTION_BY_ID_SQL = """
SELECT prediction_id, race_id, run_id, prediction_at_utc, published_at_utc, closed_at_utc, mode
FROM prediction_sets
WHERE prediction_id = :prediction_id
  AND mode = 'live'
  AND published_at_utc IS NOT NULL
  AND published_at_utc <= :as_of_utc
  AND (:run_id IS NULL OR run_id = :run_id)
"""

_TRIFECTAS_SQL = """
SELECT first_entry, second_entry, third_entry, probability
FROM trifecta_predictions
WHERE prediction_id = :prediction_id
"""

_LATEST_ANALYSIS_SQL = """
SELECT analysis_id, prediction_id, status, payload, published_at_utc
FROM race_analyses
WHERE prediction_id = :prediction_id
  AND (published_at_utc <= :at OR (:running AND published_at_utc IS NULL))
ORDER BY published_at_utc IS NULL, published_at_utc DESC, analysis_id DESC
LIMIT 1
"""

_EVIDENCE_SQL = """
SELECT
    evidence_id, metric, entry_number, value, unit, source_table, fetch_id, available_at_utc
FROM prediction_evidence
WHERE prediction_id = :prediction_id
ORDER BY evidence_id
"""


def table_exists(db: Session, table_name: str) -> bool:
    row = db.execute(text(_TABLE_EXISTS_SQL), {"table_name": table_name}).first()
    return row is not None


def get_latest_published_prediction(
    db: Session, *, race_id: int, as_of_utc: datetime, run_id: str | None = None
) -> dict[str, Any] | None:
    if not table_exists(db, "prediction_sets"):
        return None
    row = (
        db.execute(
            text(_LATEST_PREDICTION_SQL),
            {"race_id": race_id, "as_of_utc": as_of_utc, "run_id": run_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def get_published_prediction(
    db: Session, *, prediction_id: str, as_of_utc: datetime, run_id: str | None = None
) -> dict[str, Any] | None:
    if not table_exists(db, "prediction_sets"):
        return None
    row = (
        db.execute(
            text(_PREDICTION_BY_ID_SQL),
            {"prediction_id": prediction_id, "as_of_utc": as_of_utc, "run_id": run_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_trifecta_predictions(db: Session, prediction_id: str) -> list[dict[str, Any]]:
    if not table_exists(db, "trifecta_predictions"):
        return []
    rows = db.execute(text(_TRIFECTAS_SQL), {"prediction_id": prediction_id}).mappings()
    return [dict(row) for row in rows]


def get_latest_analysis(db: Session, prediction_id: str, *, at: datetime, running: bool) -> dict[str, Any] | None:
    if not table_exists(db, "race_analyses"):
        return None
    row = (
        db.execute(text(_LATEST_ANALYSIS_SQL), {"prediction_id": prediction_id, "at": at, "running": running})
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_prediction_evidence(db: Session, prediction_id: str) -> list[dict[str, Any]]:
    if not table_exists(db, "prediction_evidence"):
        return []
    rows = db.execute(text(_EVIDENCE_SQL), {"prediction_id": prediction_id}).mappings()
    return [dict(row) for row in rows]
