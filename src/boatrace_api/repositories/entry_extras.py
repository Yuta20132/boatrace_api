"""Venue observations available at the selected time, queried in batches."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def attach_extras(db: Session, entries: list[dict[str, Any]], *, race_id: int,
                  meeting_id: int | None, stadium: int, day: date, cutoff: datetime) -> None:
    boats = {e["entry_number"]: e for e in entries}
    racers = {e["racer_number"]: e for e in entries if e["racer_number"] is not None}
    params = dict(race=race_id, meeting=meeting_id, stadium=stadium, day=day, cutoff=cutoff)
    for table, fields in (
        ("original_exhibitions", "lap_time_sec, half_lap_time_sec, turn_time_sec, "
         "straight_time_sec, exhibition_rating, exhibition_rating_mark, rating_max, start_type"),
        ("entry_motor_ratings", "motor_rating, acceleration_rating, straight_rating, "
         "turn_rating, acceleration_turn_rating, approach_rating, pit_exit_rating"),
    ):
        rows = db.execute(text(f"""
            SELECT entry_number, {fields} FROM (
                SELECT x.*, ROW_NUMBER() OVER (PARTITION BY x.entry_number
                    ORDER BY f.available_at_utc DESC, x.fetch_id DESC) AS seq
                FROM {table} x JOIN source_fetches f ON f.id=x.fetch_id
                WHERE x.race_id=:race AND f.available_at_utc<=:cutoff
            ) ranked WHERE seq=1
        """), params).mappings()
        for row in rows:
            if row["entry_number"] in boats:
                boats[row["entry_number"]].update(row)

    if not racers:
        return
    comments = db.execute(text("""
        SELECT racer_number, body FROM (
            SELECT c.racer_number, c.body, ROW_NUMBER() OVER (
              PARTITION BY c.racer_number ORDER BY COALESCE(c.published_at_utc,f.available_at_utc)
              DESC, c.fetch_id DESC, c.item_index DESC) AS seq
            FROM racer_comments c JOIN source_fetches f ON f.id=c.fetch_id
            WHERE c.stadium_number=:stadium AND f.available_at_utc<=:cutoff
              AND (c.published_at_utc IS NULL OR c.published_at_utc<=:cutoff)
              AND (c.page_date IS NULL OR c.page_date<=:day)
              AND (c.race_id=:race OR (c.race_id IS NULL AND c.meeting_id=:meeting))
              AND TRIM(c.body)<>''
        ) ranked WHERE seq=1
    """), params).mappings()
    for row in comments:
        if row["racer_number"] in racers:
            racers[row["racer_number"]]["racer_comment"] = row["body"]

    if meeting_id is None:
        return
    inspections = db.execute(text("""
        SELECT racer_number, time_sec, RANK() OVER (ORDER BY time_sec) AS position,
               COUNT(*) OVER () AS measured
        FROM (
            SELECT x.*, ROW_NUMBER() OVER (PARTITION BY x.racer_number
                ORDER BY f.available_at_utc DESC, x.fetch_id DESC) AS seq
            FROM pre_inspections x JOIN source_fetches f ON f.id=x.fetch_id
            WHERE x.meeting_id=:meeting AND f.available_at_utc<=:cutoff
        ) ranked WHERE seq=1 AND time_sec>0
    """), params).mappings()
    for row in inspections:
        if row["racer_number"] in racers:
            racers[row["racer_number"]].update(
                inspection_time=row["time_sec"], inspection_rank=row["position"],
                inspection_count=row["measured"],
            )
    standings = db.execute(text("""
        SELECT racer_number, ranking, score_rate, points, penalty_points, stage_label, remarks
        FROM meeting_standings WHERE meeting_id=:meeting AND fetch_id=(
            SELECT x.fetch_id FROM meeting_standings x JOIN source_fetches f ON f.id=x.fetch_id
            WHERE x.meeting_id=:meeting AND f.available_at_utc<=:cutoff
            ORDER BY f.available_at_utc DESC, x.fetch_id DESC LIMIT 1
        ) ORDER BY stage_index
    """), params).mappings()
    for row in standings:
        if row["racer_number"] in racers:
            racers[row["racer_number"]].setdefault("standings", []).append(
                {k: v for k, v in row.items() if k != "racer_number"}
            )
