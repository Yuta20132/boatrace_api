"""Race list and detail queries against crawler collector tables."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_PUBLISHED_AS_OF = """
          sf.available_at_utc IS NOT NULL
          AND sf.available_at_utc <= :as_of_utc
"""

# Latest published race_programs row as of the reference time.
# Publication requires available_at_utc; unpublished fetches stay NULL.
_LIST_PUBLISHED_RACES_SQL = """
SELECT
    r.id AS race_id,
    r.race_date,
    r.stadium_number,
    r.race_number,
    latest.closed_at_utc,
    latest_conditions.is_cancelled
FROM races AS r
INNER JOIN (
    SELECT
        ranked.race_id,
        ranked.closed_at_utc
    FROM (
        SELECT
            p.race_id,
            p.closed_at_utc,
            ROW_NUMBER() OVER (
                PARTITION BY p.race_id
                ORDER BY sf.available_at_utc DESC, p.fetch_id DESC
            ) AS version_rank
        FROM race_programs AS p
        INNER JOIN source_fetches AS sf
            ON sf.id = p.fetch_id
        INNER JOIN races AS race_filter
            ON race_filter.id = p.race_id
        WHERE race_filter.race_date = :race_date
          AND sf.available_at_utc IS NOT NULL
          AND sf.available_at_utc <= :as_of_utc
          AND (
            :stadium_number IS NULL
            OR race_filter.stadium_number = :stadium_number
          )
    ) AS ranked
    WHERE ranked.version_rank = 1
      AND ranked.closed_at_utc IS NOT NULL
) AS latest
    ON latest.race_id = r.id
LEFT JOIN (
    SELECT
        ranked.race_id,
        ranked.is_cancelled
    FROM (
        SELECT
            c.race_id,
            c.is_cancelled,
            ROW_NUMBER() OVER (
                PARTITION BY c.race_id
                ORDER BY sf.available_at_utc DESC, c.fetch_id DESC
            ) AS version_rank
        FROM race_conditions AS c
        INNER JOIN source_fetches AS sf
            ON sf.id = c.fetch_id
        INNER JOIN races AS race_filter
            ON race_filter.id = c.race_id
        WHERE race_filter.race_date = :race_date
          AND sf.available_at_utc IS NOT NULL
          AND sf.available_at_utc <= :as_of_utc
          AND (
            :stadium_number IS NULL
            OR race_filter.stadium_number = :stadium_number
          )
    ) AS ranked
    WHERE ranked.version_rank = 1
) AS latest_conditions
    ON latest_conditions.race_id = r.id
WHERE r.race_date = :race_date
  AND (
    :stadium_number IS NULL
    OR r.stadium_number = :stadium_number
  )
ORDER BY latest.closed_at_utc, r.stadium_number, r.race_number
"""


def list_published_races(
    db: Session,
    *,
    race_date: date,
    stadium_number: int | None,
    as_of_utc: datetime,
) -> list[dict[str, Any]]:
    """Return races for a Japan-time race date with the as-of published deadline."""
    rows = db.execute(
        text(_LIST_PUBLISHED_RACES_SQL),
        {
            "race_date": race_date,
            "stadium_number": stadium_number,
            "as_of_utc": as_of_utc,
        },
    ).mappings()
    return [dict(row) for row in rows]


_GET_RACE_SQL = """
SELECT id AS race_id, race_date, stadium_number, race_number, meeting_id
FROM races
WHERE id = :race_id
"""

_LATEST_PROGRAM_SQL = f"""
SELECT closed_at_utc, title, distance_m
FROM (
    SELECT
        p.closed_at_utc,
        p.title,
        p.distance_m,
        ROW_NUMBER() OVER (
            ORDER BY sf.available_at_utc DESC, p.fetch_id DESC
        ) AS version_rank
    FROM race_programs AS p
    INNER JOIN source_fetches AS sf
        ON sf.id = p.fetch_id
    WHERE p.race_id = :race_id
      AND {_PUBLISHED_AS_OF}
) AS ranked
WHERE ranked.version_rank = 1
"""

_ENTRIES_SQL = f"""
SELECT
    e.entry_number,
    prog.racer_number,
    prog.racer_name,
    prog.rank_label,
    prog.branch_label,
    prog.age,
    prog.weight_kg,
    prog.flying_count,
    prog.late_count,
    prog.national_win_rate,
    prog.national_top_2_percent,
    prog.national_top_3_percent,
    prog.local_win_rate,
    prog.local_top_2_percent,
    prog.local_top_3_percent,
    prog.motor_number,
    prog.motor_top_2_percent,
    prog.motor_top_3_percent,
    prog.boat_number,
    prog.boat_top_2_percent,
    prog.boat_top_3_percent,
    prog.average_st,
    preview.weight_kg AS exhibition_weight_kg,
    preview.weight_adjustment_kg,
    preview.tilt_deg,
    preview.parts_changed_count,
    preview.exhibition_time_sec,
    preview.exhibition_st,
    preview.exhibition_course
FROM race_entries AS e
LEFT JOIN (
    SELECT
        ranked.entry_number,
        ranked.racer_number,
        ranked.racer_name,
        ranked.rank_label,
        ranked.branch_label,
        ranked.age,
        ranked.weight_kg,
        ranked.flying_count,
        ranked.late_count,
        ranked.national_win_rate,
        ranked.national_top_2_percent,
        ranked.national_top_3_percent,
        ranked.local_win_rate,
        ranked.local_top_2_percent,
        ranked.local_top_3_percent,
        ranked.motor_number,
        ranked.motor_top_2_percent,
        ranked.motor_top_3_percent,
        ranked.boat_number,
        ranked.boat_top_2_percent,
        ranked.boat_top_3_percent,
        ranked.average_st
    FROM (
        SELECT
            ep.entry_number,
            ep.racer_number,
            ep.racer_name,
            ep.rank_label,
            ep.branch_label,
            ep.age,
            ep.weight_kg,
            ep.flying_count,
            ep.late_count,
            ep.national_win_rate,
            ep.national_top_2_percent,
            ep.national_top_3_percent,
            ep.local_win_rate,
            ep.local_top_2_percent,
            ep.local_top_3_percent,
            ep.motor_number,
            ep.motor_top_2_percent,
            ep.motor_top_3_percent,
            ep.boat_number,
            ep.boat_top_2_percent,
            ep.boat_top_3_percent,
            ep.average_st,
            ROW_NUMBER() OVER (
                PARTITION BY ep.entry_number
                ORDER BY sf.available_at_utc DESC, ep.fetch_id DESC
            ) AS version_rank
        FROM entry_programs AS ep
        INNER JOIN source_fetches AS sf
            ON sf.id = ep.fetch_id
        WHERE ep.race_id = :race_id
          AND {_PUBLISHED_AS_OF}
    ) AS ranked
    WHERE ranked.version_rank = 1
) AS prog
    ON prog.entry_number = e.entry_number
LEFT JOIN (
    SELECT
        ranked.entry_number,
        ranked.weight_kg,
        ranked.weight_adjustment_kg,
        ranked.tilt_deg,
        ranked.parts_changed_count,
        ranked.exhibition_time_sec,
        ranked.exhibition_st,
        ranked.exhibition_course
    FROM (
        SELECT
            pv.entry_number,
            pv.weight_kg,
            pv.weight_adjustment_kg,
            pv.tilt_deg,
            pv.parts_changed_count,
            pv.exhibition_time_sec,
            pv.exhibition_st,
            pv.exhibition_course,
            ROW_NUMBER() OVER (
                PARTITION BY pv.entry_number
                ORDER BY CASE WHEN pv.exhibition_course BETWEEN 1 AND 6
                              AND pv.exhibition_time_sec > 0 AND pv.exhibition_st IS NOT NULL
                              THEN 1 ELSE 0 END DESC,
                         sf.available_at_utc DESC, pv.fetch_id DESC
            ) AS version_rank
        FROM entry_previews AS pv
        INNER JOIN source_fetches AS sf
            ON sf.id = pv.fetch_id
        WHERE pv.race_id = :race_id
          AND {_PUBLISHED_AS_OF}
    ) AS ranked
    WHERE ranked.version_rank = 1
) AS preview
    ON preview.entry_number = e.entry_number
WHERE e.race_id = :race_id
ORDER BY e.entry_number
"""

_LATEST_PREVIEW_WEATHER_SQL = f"""
SELECT wind_speed_mps, wave_height_cm, water_temperature_c,
       relative_wind_direction, weather_label, air_temperature_c
FROM (
    SELECT
        w.relative_wind_direction, w.weather_label, w.air_temperature_c,
        w.wind_speed_mps,
        w.wave_height_cm,
        w.water_temperature_c,
        ROW_NUMBER() OVER (
            ORDER BY sf.available_at_utc DESC, w.fetch_id DESC
        ) AS version_rank
    FROM race_weather AS w
    INNER JOIN source_fetches AS sf
        ON sf.id = w.fetch_id
    WHERE w.race_id = :race_id
      AND w.phase = 'preview'
      AND {_PUBLISHED_AS_OF}
) AS ranked
WHERE ranked.version_rank = 1
"""

_LATEST_CONDITIONS_SQL = f"""
SELECT is_fixed_entry, has_stabilizer, is_cancelled, withdrawn_entries
FROM (
    SELECT
        c.is_fixed_entry,
        c.has_stabilizer,
        c.is_cancelled,
        c.withdrawn_entries,
        ROW_NUMBER() OVER (
            ORDER BY sf.available_at_utc DESC, c.fetch_id DESC
        ) AS version_rank
    FROM race_conditions AS c
    INNER JOIN source_fetches AS sf
        ON sf.id = c.fetch_id
    WHERE c.race_id = :race_id
      AND {_PUBLISHED_AS_OF}
) AS ranked
WHERE ranked.version_rank = 1
"""


def _params(race_id: int, as_of_utc: datetime) -> dict[str, Any]:
    return {"race_id": race_id, "as_of_utc": as_of_utc}


def get_race(db: Session, race_id: int) -> dict[str, Any] | None:
    row = db.execute(text(_GET_RACE_SQL), {"race_id": race_id}).mappings().first()
    return dict(row) if row is not None else None


def get_published_program(
    db: Session, *, race_id: int, as_of_utc: datetime
) -> dict[str, Any] | None:
    row = db.execute(text(_LATEST_PROGRAM_SQL), _params(race_id, as_of_utc)).mappings().first()
    return dict(row) if row is not None else None


def list_published_entries(
    db: Session, *, race_id: int, as_of_utc: datetime
) -> list[dict[str, Any]]:
    rows = db.execute(text(_ENTRIES_SQL), _params(race_id, as_of_utc)).mappings()
    return [dict(row) for row in rows]


def get_published_preview_weather(
    db: Session, *, race_id: int, as_of_utc: datetime
) -> dict[str, Any] | None:
    row = (
        db.execute(text(_LATEST_PREVIEW_WEATHER_SQL), _params(race_id, as_of_utc))
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def get_published_conditions(
    db: Session, *, race_id: int, as_of_utc: datetime
) -> dict[str, Any] | None:
    row = (
        db.execute(text(_LATEST_CONDITIONS_SQL), _params(race_id, as_of_utc)).mappings().first()
    )
    return dict(row) if row is not None else None


def list_racer_entries(db: Session, racer_number: int, as_of_utc: datetime) -> list[dict[str, Any]]:
    # Check the latest published version of each boat, including replacements.
    query = text("""
        SELECT DISTINCT r.id AS race_id, r.race_date, r.stadium_number, r.race_number,
               ep.racer_name
        FROM entry_programs ep
        JOIN races r ON r.id = ep.race_id
        JOIN source_fetches sf ON sf.id = ep.fetch_id
        WHERE ep.racer_number = :racer_number AND sf.available_at_utc <= :as_of
          AND NOT EXISTS (
            SELECT 1 FROM entry_programs newer
            JOIN source_fetches ns ON ns.id = newer.fetch_id
            WHERE newer.race_id = ep.race_id AND newer.entry_number = ep.entry_number
              AND ns.available_at_utc <= :as_of
              AND (ns.available_at_utc, newer.fetch_id) > (sf.available_at_utc, ep.fetch_id)
          )
        ORDER BY r.race_date DESC, r.race_number DESC, r.id DESC
    """)
    rows = db.execute(query, {"racer_number": racer_number, "as_of": as_of_utc})
    return [dict(row) for row in rows.mappings()]


def list_tides(db: Session, stadium: int, day: date, cutoff: datetime):
    from datetime import time, timedelta
    start = datetime.combine(day, time.min) - timedelta(hours=9)
    rows = db.execute(text("""
        SELECT station_code, datum, tide_kind, target_at_utc, height_cm FROM (
            SELECT t.*, ROW_NUMBER() OVER (
                PARTITION BY t.station_code,t.tide_kind,t.target_at_utc
                ORDER BY f.available_at_utc DESC,t.fetch_id DESC
            ) AS seq
            FROM tide_observations t JOIN source_fetches f ON f.id=t.fetch_id
            WHERE t.stadium_number=:stadium AND f.available_at_utc<=:cutoff
              AND t.target_at_utc>=:start AND t.target_at_utc<:end
              AND (t.tide_kind='predicted' OR
                   (t.tide_kind='observed' AND t.target_at_utc<=:cutoff))
        ) latest WHERE seq=1 AND height_cm IS NOT NULL
        ORDER BY station_code, tide_kind, target_at_utc
    """), dict(stadium=stadium, cutoff=cutoff, start=start, end=start+timedelta(days=1)))
    return [dict(row) for row in rows.mappings()]
