"""Assemble race detail from published crawler rows."""

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from boatrace_api.repositories.entry_extras import attach_extras
from boatrace_api.repositories.races import (
    list_tides,
    get_published_conditions,
    get_published_preview_weather,
    get_published_program,
    get_race,
    list_published_entries,
)
from boatrace_api.schemas.race import (
    RaceConditions,
    RaceDetailData,
    RaceEntry,
    RaceInfo,
    RaceWeather,
)
from boatrace_api.services.entry_history import attach_history
from boatrace_api.services.predictions import get_race_detail_prediction
from boatrace_api.services.races import as_utc_datetime, race_status_for_race


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _as_bool(value: Any) -> bool:
    return bool(value) if value is not None else False


def _withdrawn_entries(value: Any) -> list[int]:
    if value is None:
        return []
    parsed = json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, list):
        return []
    return [int(item) for item in parsed]


def _race_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def get_race_detail_data(
    db: Session,
    *,
    race_id: str,
    as_of: datetime,
    include_running: bool = False,
) -> RaceDetailData | None:
    if not race_id.isdigit():
        return None

    race_pk = int(race_id)
    race_row = get_race(db, race_pk)
    if race_row is None:
        return None

    as_of_utc = as_utc_datetime(as_of)
    as_of_naive = as_of_utc.replace(tzinfo=None)
    program = get_published_program(db, race_id=race_pk, as_of_utc=as_of_naive)
    if program is None or program["closed_at_utc"] is None:
        return None

    closed_at_utc = as_utc_datetime(program["closed_at_utc"])
    conditions_row = get_published_conditions(db, race_id=race_pk, as_of_utc=as_of_naive)
    weather_row = get_published_preview_weather(db, race_id=race_pk, as_of_utc=as_of_naive)
    entry_rows = list_published_entries(db, race_id=race_pk, as_of_utc=as_of_naive)

    attach_extras(
        db, entry_rows, race_id=race_pk, meeting_id=race_row["meeting_id"],
        stadium=race_row["stadium_number"], day=_race_date(race_row["race_date"]),
        cutoff=min(as_of_naive, closed_at_utc.replace(tzinfo=None)),
    )
    attach_history(
        db, entry_rows, day=_race_date(race_row["race_date"]),
        stadium=race_row["stadium_number"], number=race_row["race_number"],
        meeting_id=race_row["meeting_id"], cutoff=as_of_naive,
    )

    is_cancelled = _as_bool(conditions_row["is_cancelled"]) if conditions_row else False
    race_status = race_status_for_race(
        db,
        race_id=race_pk,
        as_of=as_of_utc,
        closed_at_utc=closed_at_utc,
        cancelled=is_cancelled,
    )
    prediction, analysis, prediction_status = get_race_detail_prediction(
        db, race_id=race_pk, as_of=as_of_utc, include_running=include_running
    )

    return RaceDetailData(
        tides=list_tides(db, race_row["stadium_number"], _race_date(race_row["race_date"]), as_of_naive),
        race=RaceInfo(
            race_id=str(race_row["race_id"]),
            race_date=_race_date(race_row["race_date"]),
            stadium_number=int(race_row["stadium_number"]),
            race_number=int(race_row["race_number"]),
            closed_at_utc=closed_at_utc,
            race_status=race_status,
            prediction_status=prediction_status,
            title=program["title"],
            distance_m=_optional_int(program["distance_m"]),
        ),
        entries=[
            RaceEntry.model_validate({**row, "racer_number": _optional_str(row["racer_number"])})
            for row in entry_rows
        ],
        weather=(
            None
            if weather_row is None
            else RaceWeather(
                relative_wind_direction=weather_row["relative_wind_direction"],
                weather_label=weather_row["weather_label"],
                air_temperature_c=weather_row["air_temperature_c"],
                wind_speed_mps=_optional_float(weather_row["wind_speed_mps"]),
                wave_height_cm=_optional_float(weather_row["wave_height_cm"]),
                water_temperature_c=_optional_float(weather_row["water_temperature_c"]),
            )
        ),
        conditions=RaceConditions(
            is_fixed_entry=_as_bool(conditions_row["is_fixed_entry"]) if conditions_row else False,
            has_stabilizer=_as_bool(conditions_row["has_stabilizer"]) if conditions_row else False,
            is_cancelled=is_cancelled,
            withdrawn_entries=(
                _withdrawn_entries(conditions_row["withdrawn_entries"]) if conditions_row else []
            ),
        ),
        prediction=prediction,
        analysis=analysis,
        warnings=[],
    )
