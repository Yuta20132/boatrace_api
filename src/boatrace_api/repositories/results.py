"""Result queries against published crawler rows."""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_LATEST_PUBLISHED_RESULT_SQL = """
SELECT
    ranked.race_id,
    ranked.fetch_id,
    ranked.technique_label,
    ranked.refund_entries,
    ranked.result_status,
    ranked.available_at_utc
FROM (
    SELECT
        r.race_id,
        r.fetch_id,
        r.technique_label,
        r.refund_entries,
        r.result_status,
        sf.available_at_utc,
        ROW_NUMBER() OVER (
            ORDER BY sf.available_at_utc DESC, r.fetch_id DESC
        ) AS version_rank
    FROM race_results AS r
    INNER JOIN source_fetches AS sf
        ON sf.id = r.fetch_id
    WHERE r.race_id = :race_id
      AND sf.available_at_utc IS NOT NULL
      AND (:as_of_utc IS NULL OR sf.available_at_utc <= :as_of_utc)
) AS ranked
WHERE ranked.version_rank = 1
"""

_ENTRY_RESULTS_SQL = """
SELECT entry_number, actual_course, actual_st, race_time_sec, place_code, place_label
FROM entry_results
WHERE race_id = :race_id
  AND fetch_id = :fetch_id
ORDER BY entry_number
"""

_PAYOUTS_SQL = """
SELECT bet_type, combination, amount_yen, popularity
FROM payouts
WHERE race_id = :race_id
  AND fetch_id = :fetch_id
ORDER BY bet_type, item_index
"""


def get_latest_published_result(
    db: Session, race_id: int, as_of_utc: datetime | None = None
) -> dict[str, Any] | None:
    row = (
        db.execute(
            text(_LATEST_PUBLISHED_RESULT_SQL),
            {"race_id": race_id, "as_of_utc": as_of_utc},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def list_entry_results(db: Session, *, race_id: int, fetch_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        text(_ENTRY_RESULTS_SQL),
        {"race_id": race_id, "fetch_id": fetch_id},
    ).mappings()
    return [dict(row) for row in rows]


def list_payouts(db: Session, *, race_id: int, fetch_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        text(_PAYOUTS_SQL),
        {"race_id": race_id, "fetch_id": fetch_id},
    ).mappings()
    return [dict(row) for row in rows]
