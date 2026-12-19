"""Assemble trifecta odds from one published snapshot."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from boatrace_api.repositories.odds import get_published_odds_snapshot, list_trifecta_odds
from boatrace_api.repositories.races import get_published_program, get_race
from boatrace_api.schemas.odds import OddsData, TrifectaOddsItem
from boatrace_api.services.races import as_utc_datetime


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _optional_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    return as_utc_datetime(value)


def get_race_odds_data(
    db: Session,
    *,
    race_id: str,
    as_of: datetime,
) -> OddsData | None:
    if not race_id.isdigit():
        return None

    race_pk = int(race_id)
    if get_race(db, race_pk) is None:
        return None

    as_of_utc = as_utc_datetime(as_of)
    as_of_naive = as_of_utc.replace(tzinfo=None)
    program = get_published_program(db, race_id=race_pk, as_of_utc=as_of_naive)
    exclude_closing = False
    if program is not None and program["closed_at_utc"] is not None:
        exclude_closing = as_of_utc < as_utc_datetime(program["closed_at_utc"])

    snapshot = get_published_odds_snapshot(
        db,
        race_id=race_pk,
        as_of_utc=as_of_naive,
        exclude_closing=exclude_closing,
    )
    if snapshot is None:
        return OddsData(race_id=str(race_pk), trifectas=[])

    fetch_id = int(snapshot["fetch_id"])
    trifectas = [
        TrifectaOddsItem(
            combination=(
                int(row["first_entry"]),
                int(row["second_entry"]),
                int(row["third_entry"]),
            ),
            odds=_optional_float(row["odds"]),
        )
        for row in list_trifecta_odds(db, race_id=race_pk, fetch_id=fetch_id)
    ]
    return OddsData(
        race_id=str(race_pk),
        fetch_id=str(fetch_id),
        is_closing=bool(snapshot["is_closing"]),
        updated_at_utc=_optional_utc(snapshot["source_updated_at_utc"]),
        available_at_utc=_optional_utc(snapshot["available_at_utc"]),
        trifectas=trifectas,
    )
