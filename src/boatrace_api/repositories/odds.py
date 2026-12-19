"""Odds queries against published crawler snapshots."""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_LATEST_ODDS_SNAPSHOT_SQL = """
SELECT
    ranked.race_id,
    ranked.fetch_id,
    ranked.source_updated_at_utc,
    ranked.is_closing,
    ranked.available_at_utc
FROM (
    SELECT
        s.race_id,
        s.fetch_id,
        s.source_updated_at_utc,
        s.is_closing,
        sf.available_at_utc,
        ROW_NUMBER() OVER (
            ORDER BY sf.available_at_utc DESC, s.fetch_id DESC
        ) AS version_rank
    FROM odds_snapshots AS s
    INNER JOIN source_fetches AS sf
        ON sf.id = s.fetch_id
    WHERE s.race_id = :race_id
      AND s.page_kind = 'odds3t'
      AND sf.available_at_utc IS NOT NULL
      AND sf.available_at_utc <= :as_of_utc
      AND (
        :exclude_closing = 0
        OR s.is_closing IS NULL
        OR s.is_closing = 0
      )
) AS ranked
WHERE ranked.version_rank = 1
"""

_TRIFECTA_ODDS_SQL = """
SELECT first_entry, second_entry, third_entry, odds
FROM trifecta_odds
WHERE race_id = :race_id
  AND fetch_id = :fetch_id
ORDER BY first_entry, second_entry, third_entry
"""


def get_published_odds_snapshot(
    db: Session,
    *,
    race_id: int,
    as_of_utc: datetime,
    exclude_closing: bool,
) -> dict[str, Any] | None:
    row = (
        db.execute(
            text(_LATEST_ODDS_SNAPSHOT_SQL),
            {
                "race_id": race_id,
                "as_of_utc": as_of_utc,
                "exclude_closing": 1 if exclude_closing else 0,
            },
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_trifecta_odds(
    db: Session, *, race_id: int, fetch_id: int
) -> list[dict[str, Any]]:
    rows = db.execute(
        text(_TRIFECTA_ODDS_SQL),
        {"race_id": race_id, "fetch_id": fetch_id},
    ).mappings()
    return [dict(row) for row in rows]
