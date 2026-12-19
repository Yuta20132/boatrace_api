"""Assemble the race list from published crawler rows."""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from boatrace_api.repositories.races import list_published_races
from boatrace_api.repositories.results import get_latest_published_result
from boatrace_api.schemas.common import RaceStatus
from boatrace_api.schemas.race import RaceSummary

_CANCELLED_RESULT_STATUSES = {"cancelled", "canceled", "void", "中止", "不成立"}


def as_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def race_status_from_deadline(*, as_of: datetime, closed_at_utc: datetime) -> RaceStatus:
    if as_of < closed_at_utc:
        return "open"
    return "closed"


def _result_is_cancelled(result_status: Any) -> bool:
    if result_status is None:
        return False
    label = str(result_status).strip()
    return label.lower() in _CANCELLED_RESULT_STATUSES or label in _CANCELLED_RESULT_STATUSES


def race_status_for_race(
    db: Session,
    *,
    race_id: int,
    as_of: datetime,
    closed_at_utc: datetime,
    cancelled: bool,
) -> RaceStatus:
    if cancelled:
        return "cancelled"
    result_row = get_latest_published_result(
        db, race_id, as_of_utc=as_utc_datetime(as_of).replace(tzinfo=None)
    )
    if result_row is not None:
        if _result_is_cancelled(result_row.get("result_status")):
            return "cancelled"
        return "finished"
    return race_status_from_deadline(as_of=as_of, closed_at_utc=closed_at_utc)


def _to_summary(db: Session, row: dict[str, Any], as_of: datetime) -> RaceSummary:
    closed_at_utc = as_utc_datetime(row["closed_at_utc"])
    race_date = row["race_date"]
    if not isinstance(race_date, date):
        race_date = date.fromisoformat(str(race_date))
    cancelled = bool(row.get("is_cancelled"))
    race_id = int(row["race_id"])
    from boatrace_api.services.predictions import prediction_status_for_race

    return RaceSummary(
        race_id=str(race_id),
        race_date=race_date,
        stadium_number=int(row["stadium_number"]),
        race_number=int(row["race_number"]),
        closed_at_utc=closed_at_utc,
        race_status=race_status_for_race(
            db,
            race_id=race_id,
            as_of=as_of,
            closed_at_utc=closed_at_utc,
            cancelled=cancelled,
        ),
        prediction_status=prediction_status_for_race(db, race_id=race_id, as_of=as_of),
    )


def list_races_for_date(
    db: Session,
    *,
    race_date: date,
    stadium_number: int | None,
    as_of: datetime,
) -> list[RaceSummary]:
    as_of_utc = as_utc_datetime(as_of)
    rows = list_published_races(
        db,
        race_date=race_date,
        stadium_number=stadium_number,
        as_of_utc=as_of_utc.replace(tzinfo=None),
    )
    return [_to_summary(db, row, as_of_utc) for row in rows]
