from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from boatrace_api.config import get_settings
from boatrace_api.repositories.predictions import table_exists


def decisions(
    db: Session,
    as_of: datetime,
    *,
    race_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
):
    if not all(table_exists(db, t) for t in ("paper_decisions", "prediction_sets")):
        return []
    settlement = ""
    fields = ""
    if race_id is None and table_exists(db, "paper_settlements"):
        settlement = """LEFT JOIN paper_settlements s
            ON s.prediction_id COLLATE utf8mb4_bin = p.prediction_id COLLATE utf8mb4_bin
            AND s.settled_at_utc<=:at AND s.settled_at_utc>=p.closed_at_utc"""
        fields = ",s.settled_at_utc,s.outcome,s.returned_per_bet_yen"
    scope = (
        "r.id=:race" if race_id is not None else "r.race_date BETWEEN :start AND :end"
    )
    return (
        db.execute(
            text(f"""
        SELECT r.id AS race_id,r.stadium_number,r.race_date,r.race_number,
               p.prediction_id,p.published_at_utc,d.family,d.decision,d.stakes_yen {fields}
        FROM races r JOIN prediction_sets p ON p.race_id=r.id
        JOIN paper_decisions d
          ON d.prediction_id COLLATE utf8mb4_bin = p.prediction_id COLLATE utf8mb4_bin
        {settlement}
        WHERE {scope} AND r.stadium_number=24 AND p.mode='live'
          AND p.prediction_at_utc<=p.published_at_utc AND p.published_at_utc<p.closed_at_utc
          AND p.published_at_utc<=:at AND (:run IS NULL OR p.run_id=:run)
        ORDER BY r.race_date DESC,r.race_number DESC,d.family,
                 p.prediction_at_utc DESC,p.published_at_utc DESC,p.prediction_id DESC
    """),
            {
                "race": race_id,
                "at": as_of.replace(tzinfo=None),
                "start": start,
                "end": end,
                "run": get_settings().selected_run_id,
            },
        )
        .mappings()
        .all()
    )
