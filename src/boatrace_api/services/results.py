"""Assemble the latest published race result."""

import json
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from boatrace_api.repositories.races import get_race
from boatrace_api.repositories.results import (
    get_latest_published_result,
    list_entry_results,
    list_payouts,
)
from boatrace_api.schemas.common import ResultStatus
from boatrace_api.schemas.result import EntryResult, PayoutItem, ResultData
from boatrace_api.services.races import as_utc_datetime

_CANCELLED_STATUSES = {"cancelled", "canceled", "void", "中止", "不成立"}


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _refund_entries(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, (bytes, bytearray)):
        value = value.decode()
    parsed = json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, list):
        return []
    return [int(item) for item in parsed]


def _result_status(raw: str | None) -> ResultStatus:
    if raw is None:
        return "confirmed"
    label = raw.strip()
    normalized = label.lower()
    if normalized in _CANCELLED_STATUSES or label in _CANCELLED_STATUSES:
        return "cancelled"
    return "confirmed"


def get_race_result_data(db: Session, *, race_id: str) -> ResultData | None:
    if not race_id.isdigit():
        return None

    race_pk = int(race_id)
    if get_race(db, race_pk) is None:
        return None

    result_row = get_latest_published_result(db, race_pk)
    if result_row is None:
        return ResultData(race_id=str(race_pk), status="pending")

    fetch_id = int(result_row["fetch_id"])
    entries: list[EntryResult] = []
    for row in list_entry_results(db, race_id=race_pk, fetch_id=fetch_id):
        place_code = row["place_code"]
        finish_order = int(place_code) if place_code is not None and 1 <= int(place_code) <= 6 else None
        status_code = None
        if place_code is not None and int(place_code) > 6:
            status_code = row["place_label"] or str(place_code)
        entries.append(
            EntryResult(
                entry_number=int(row["entry_number"]),
                finish_order=finish_order,
                start_timing=_optional_float(row["actual_st"]),
                race_time_sec=_optional_float(row["race_time_sec"]),
                course=None if row["actual_course"] is None else int(row["actual_course"]),
                status_code=status_code,
            )
        )

    payouts: list[PayoutItem] = []
    for row in list_payouts(db, race_id=race_pk, fetch_id=fetch_id):
        if row["amount_yen"] is None or row["combination"] is None:
            continue
        payouts.append(
            PayoutItem(
                bet_type=row["bet_type"],
                combination=row["combination"],
                payout_yen=int(row["amount_yen"]),
                popularity=None if row["popularity"] is None else int(row["popularity"]),
            )
        )

    confirmed_at = result_row["available_at_utc"]
    return ResultData(
        race_id=str(race_pk),
        status=_result_status(result_row["result_status"]),
        winning_technique=result_row["technique_label"],
        confirmed_at_utc=None if confirmed_at is None else as_utc_datetime(confirmed_at),
        entries=entries,
        payouts=payouts,
        refund_entries=_refund_entries(result_row["refund_entries"]),
    )
