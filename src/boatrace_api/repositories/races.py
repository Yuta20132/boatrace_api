"""Race list queries against crawler collector tables."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

# Latest published race_programs row as of the reference time.
# Publication requires available_at_utc; unpublished fetches stay NULL.
_LIST_PUBLISHED_RACES_SQL = """
SELECT
    r.id AS race_id,
    r.race_date,
    r.stadium_number,
    r.race_number,
    latest.closed_at_utc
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
