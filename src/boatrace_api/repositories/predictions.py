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


def pre_exhibition_id(db: Session, prediction: dict[str, Any]) -> str | None:
    return db.execute(text("""
        SELECT p.prediction_id FROM prediction_sets p
        JOIN (
            SELECT MIN(f.available_at_utc) AS first_seen
            FROM entry_previews e JOIN source_fetches f ON f.id=e.fetch_id
            WHERE e.race_id=:race_id AND e.exhibition_time_sec IS NOT NULL
        ) exhibition ON exhibition.first_seen<=:prediction_at_utc
        WHERE p.race_id=:race_id AND p.run_id=:run_id AND p.mode='live'
          AND p.closed_at_utc=:closed_at_utc AND p.published_at_utc<exhibition.first_seen
          AND p.prediction_at_utc<exhibition.first_seen
        ORDER BY p.prediction_at_utc DESC, p.published_at_utc DESC, p.prediction_id DESC LIMIT 1
    """), prediction).scalar()


def top_five_record(db: Session, prediction: dict[str, Any]) -> tuple[int, int]:
    # One latest live prediction per earlier race. Only results known when predicting count.
    row = db.execute(text("""
        WITH earlier AS (
            SELECT race_id,prediction_id,closed_at_utc,ROW_NUMBER() OVER (
                PARTITION BY race_id ORDER BY prediction_at_utc DESC,published_at_utc DESC,
                prediction_id DESC) AS seq
            FROM prediction_sets
            WHERE mode='live' AND run_id=:run_id AND race_id<>:race_id
              AND published_at_utc<closed_at_utc AND closed_at_utc<:prediction_at_utc
        ), settled AS (
            SELECT e.prediction_id, e.race_id, r.fetch_id
            FROM earlier e JOIN race_results r ON r.race_id=e.race_id
            WHERE e.seq=1 AND r.fetch_id=(
                SELECT x.fetch_id FROM race_results x JOIN source_fetches f ON f.id=x.fetch_id
                WHERE x.race_id=e.race_id AND f.available_at_utc<=:prediction_at_utc
                ORDER BY f.available_at_utc DESC,x.fetch_id DESC LIMIT 1
            ) AND (r.result_status IS NULL OR r.result_status IN ('finished','confirmed','確定','成立'))
            ORDER BY e.closed_at_utc DESC,e.race_id DESC LIMIT 100
        ), ranked AS (
            SELECT t.*,s.race_id,s.fetch_id,ROW_NUMBER() OVER (
                PARTITION BY t.prediction_id ORDER BY t.probability DESC,
                t.first_entry,t.second_entry,t.third_entry) AS pos,
                COUNT(*) OVER (PARTITION BY t.prediction_id) AS n
            FROM settled s JOIN trifecta_predictions t ON t.prediction_id=s.prediction_id
        ), podium AS (
            SELECT s.race_id,MAX(CASE WHEN er.place_code=1 THEN er.entry_number END) AS a,
                MAX(CASE WHEN er.place_code=2 THEN er.entry_number END) AS b,
                MAX(CASE WHEN er.place_code=3 THEN er.entry_number END) AS c
            FROM settled s JOIN entry_results er ON er.race_id=s.race_id AND er.fetch_id=s.fetch_id
            WHERE er.place_code IN (1,2,3) GROUP BY s.race_id
            HAVING COUNT(*)=3 AND COUNT(DISTINCT er.place_code)=3
        )
        SELECT COUNT(DISTINCT t.race_id), SUM(CASE WHEN t.first_entry=p.a
          AND t.second_entry=p.b AND t.third_entry=p.c THEN 1 ELSE 0 END)
        FROM ranked t JOIN podium p ON t.race_id=p.race_id WHERE t.pos<=5 AND t.n=120
    """), prediction).one()
    return int(row[0]), int(row[1] or 0)
