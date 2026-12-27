"""Assemble prediction, analysis, and evidence responses without inventing rows."""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from boatrace_api.repositories.predictions import (
    pre_exhibition_id,
    top_five_record,
    get_latest_analysis,
    get_latest_published_prediction,
    get_published_prediction,
    list_prediction_evidence,
    list_trifecta_predictions,
)
from boatrace_api.config import get_settings
from boatrace_api.repositories.races import (
    get_published_conditions,
    get_published_program,
    get_race,
)
from boatrace_api.schemas.analysis import AnalysisData, AnalysisPayload
from boatrace_api.schemas.common import PredictionStatus
from boatrace_api.schemas.prediction import (
    EvidenceItem,
    EvidenceListData,
    PredictionDetailData,
    PredictionSummaryData,
    TrifectaItem,
)
from boatrace_api.schemas.race import RaceDetailPrediction
from boatrace_api.services.races import as_utc_datetime

_COMPLETE_TRIFECTA_COUNT = 120
_ANALYSIS_STATUSES = {"pending", "running", "ready", "fallback", "failed"}


def _adopted_run_id() -> str | None:
    return get_settings().selected_run_id


def _optional_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    return as_utc_datetime(value)


def _as_bool(value: Any) -> bool:
    return bool(value) if value is not None else False


def _probability(value: Any) -> float:
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _withdrawn_entries(value: Any) -> list[int]:
    if value is None:
        return []
    parsed = json.loads(value) if isinstance(value, str) else value
    if not isinstance(parsed, list):
        return []
    return [int(item) for item in parsed]


def _race_blocks_prediction(db: Session, *, race_id: int, as_of_utc: datetime) -> bool:
    conditions = get_published_conditions(db, race_id=race_id, as_of_utc=as_of_utc)
    if conditions is None:
        return False
    return _as_bool(conditions["is_cancelled"]) or bool(
        _withdrawn_entries(conditions["withdrawn_entries"])
    )


def _deadline_changed(
    db: Session, *, race_id: int, as_of_utc: datetime, prediction_closed_at: Any
) -> bool:
    program = get_published_program(db, race_id=race_id, as_of_utc=as_of_utc)
    if program is None or program["closed_at_utc"] is None or prediction_closed_at is None:
        return False
    return as_utc_datetime(program["closed_at_utc"]) != as_utc_datetime(prediction_closed_at)


def _prediction_is_current(
    db: Session, row: dict[str, Any], *, as_of_utc: datetime
) -> bool:
    race_id = int(row["race_id"])
    if _race_blocks_prediction(db, race_id=race_id, as_of_utc=as_of_utc):
        return False
    return not _deadline_changed(
        db,
        race_id=race_id,
        as_of_utc=as_of_utc,
        prediction_closed_at=row.get("closed_at_utc"),
    )


def _complete_trifectas(rows: list[dict[str, Any]]) -> list[TrifectaItem] | None:
    if len(rows) != _COMPLETE_TRIFECTA_COUNT:
        return None
    items = [
        TrifectaItem(
            combination=(
                int(row["first_entry"]),
                int(row["second_entry"]),
                int(row["third_entry"]),
            ),
            probability=_probability(row["probability"]),
        )
        for row in rows
    ]
    items.sort(key=lambda item: (-item.probability, item.combination))
    return items


def _place_probabilities(items: list[TrifectaItem], position: int) -> list[float]:
    totals = [0.0] * 6
    for item in items:
        totals[item.combination[position] - 1] += item.probability
    return totals


def _ready_prediction(
    db: Session, row: dict[str, Any]
) -> tuple[dict[str, Any], list[TrifectaItem]] | None:
    trifectas = _complete_trifectas(list_trifecta_predictions(db, str(row["prediction_id"])))
    if trifectas is None:
        return None
    return row, trifectas


def prediction_status_for_race(
    db: Session, *, race_id: int, as_of: datetime
) -> PredictionStatus:
    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    if _race_blocks_prediction(db, race_id=race_id, as_of_utc=as_of_utc):
        return "unavailable"
    row = get_latest_published_prediction(
        db, race_id=race_id, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    ready = None if row is None else _ready_prediction(db, row)
    if ready is None:
        return "pending"
    if not _prediction_is_current(db, ready[0], as_of_utc=as_of_utc):
        return "unavailable"
    return "ready"


def get_race_prediction_summary(
    db: Session, *, race_id: str, as_of: datetime
) -> PredictionSummaryData | None:
    if not race_id.isdigit():
        return None
    race_pk = int(race_id)
    if get_race(db, race_pk) is None:
        return None

    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    if _race_blocks_prediction(db, race_id=race_pk, as_of_utc=as_of_utc):
        return PredictionSummaryData(race_id=str(race_pk), status="unavailable")

    row = get_latest_published_prediction(
        db, race_id=race_pk, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    ready = None if row is None else _ready_prediction(db, row)
    if ready is None:
        return PredictionSummaryData(race_id=str(race_pk), status="pending")
    if not _prediction_is_current(db, ready[0], as_of_utc=as_of_utc):
        return PredictionSummaryData(race_id=str(race_pk), status="unavailable")

    prediction, _trifectas = ready
    return PredictionSummaryData(
        race_id=str(race_pk),
        prediction_id=str(prediction["prediction_id"]),
        run_id=str(prediction["run_id"]),
        prediction_at_utc=as_utc_datetime(prediction["prediction_at_utc"]),
        published_at_utc=as_utc_datetime(prediction["published_at_utc"]),
        status="ready",
    )


def get_prediction_detail(
    db: Session, *, prediction_id: str, as_of: datetime, limit: int
) -> tuple[PredictionDetailData, int] | None:
    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    row = get_published_prediction(
        db, prediction_id=prediction_id, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    if row is None:
        return None
    ready = _ready_prediction(db, row)
    if ready is None or not _prediction_is_current(db, ready[0], as_of_utc=as_of_utc):
        return None
    prediction, trifectas = ready
    prior_id = pre_exhibition_id(db, prediction)
    prior = _complete_trifectas(list_trifecta_predictions(db, prior_id)) if prior_id else None
    evaluated, hits = top_five_record(db, prediction)
    return (
        PredictionDetailData(
            race_id=str(prediction["race_id"]),
            prediction_id=str(prediction["prediction_id"]),
            run_id=str(prediction["run_id"]),
            prediction_at_utc=as_utc_datetime(prediction["prediction_at_utc"]),
            published_at_utc=as_utc_datetime(prediction["published_at_utc"]),
            first_place_probabilities=_place_probabilities(trifectas, 0),
            second_place_probabilities=_place_probabilities(trifectas, 1),
            third_place_probabilities=_place_probabilities(trifectas, 2),
            before_exhibition_first=_place_probabilities(prior, 0) if prior else None,
            evaluated_races=evaluated,
            top_five_hits=hits,
            trifectas=trifectas[:limit],
        ),
        len(trifectas),
    )


def _payload(value: Any) -> AnalysisPayload | None:
    if value is None:
        return None
    parsed = json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value
    if not isinstance(parsed, dict):
        return None
    return AnalysisPayload.model_validate(parsed)


def get_prediction_analysis(
    db: Session, *, prediction_id: str, as_of: datetime, include_running: bool = False
) -> tuple[AnalysisData, int | None] | None:
    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    prediction = get_published_prediction(
        db, prediction_id=prediction_id, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    if (
        prediction is None
        or _ready_prediction(db, prediction) is None
        or not _prediction_is_current(db, prediction, as_of_utc=as_of_utc)
    ):
        return None

    row = get_latest_analysis(db, prediction_id, at=as_of_utc, running=include_running)
    if row is None:
        return (
            AnalysisData(prediction_id=prediction_id, status="pending"),
            5,
        )

    published_at = _optional_utc(row["published_at_utc"])
    status = str(row["status"]) if row["status"] in _ANALYSIS_STATUSES else "pending"
    if published_at is None or published_at > as_utc_datetime(as_of):
        if status in {"ready", "fallback", "failed"}:
            status = "pending"
        return (
            AnalysisData(prediction_id=prediction_id, status=status),
            5 if status in {"pending", "running"} else None,
        )

    payload = _payload(row["payload"]) if status in {"ready", "fallback"} else None
    return (
        AnalysisData(
            analysis_id=None if row["analysis_id"] is None else str(row["analysis_id"]),
            prediction_id=prediction_id,
            status=status,
            published_at_utc=published_at,
            payload=payload,
        ),
        5 if status in {"pending", "running"} else None,
    )


def get_prediction_evidence(
    db: Session, *, prediction_id: str, as_of: datetime
) -> EvidenceListData | None:
    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    prediction = get_published_prediction(
        db, prediction_id=prediction_id, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    if (
        prediction is None
        or _ready_prediction(db, prediction) is None
        or not _prediction_is_current(db, prediction, as_of_utc=as_of_utc)
    ):
        return None

    items: list[EvidenceItem] = []
    for row in list_prediction_evidence(db, prediction_id):
        available_at = as_utc_datetime(row["available_at_utc"])
        if available_at > min(as_utc_datetime(as_of), as_utc_datetime(prediction["prediction_at_utc"])):
            continue
        value = row["value"]
        if isinstance(value, Decimal):
            value = float(value)
        items.append(
            EvidenceItem(
                evidence_id=str(row["evidence_id"]),
                metric=str(row["metric"]),
                entry_number=None if row["entry_number"] is None else int(row["entry_number"]),
                value=value,
                unit=None if row["unit"] is None else str(row["unit"]),
                source_table=str(row["source_table"]),
                fetch_id=str(row["fetch_id"]),
                available_at_utc=available_at,
            )
        )
    return EvidenceListData(prediction_id=prediction_id, items=items)


def get_race_detail_prediction(
    db: Session, *, race_id: int, as_of: datetime, include_running: bool = False
) -> tuple[RaceDetailPrediction | None, AnalysisData | None, PredictionStatus]:
    status = prediction_status_for_race(db, race_id=race_id, as_of=as_of)
    if status != "ready":
        return None, None, status

    as_of_utc = as_utc_datetime(as_of).replace(tzinfo=None)
    row = get_latest_published_prediction(
        db, race_id=race_id, as_of_utc=as_of_utc, run_id=_adopted_run_id()
    )
    ready = None if row is None else _ready_prediction(db, row)
    if ready is None:
        return None, None, "pending"
    prediction, trifectas = ready
    analysis, _retry = get_prediction_analysis(
        db, prediction_id=str(prediction["prediction_id"]), as_of=as_of, include_running=include_running
    ) or (
        AnalysisData(prediction_id=str(prediction["prediction_id"]), status="pending"),
        5,
    )
    return (
        RaceDetailPrediction(
            prediction_id=str(prediction["prediction_id"]),
            run_id=str(prediction["run_id"]),
            prediction_at_utc=as_utc_datetime(prediction["prediction_at_utc"]),
            published_at_utc=as_utc_datetime(prediction["published_at_utc"]),
            top_trifectas=trifectas[:5],
        ),
        analysis,
        "ready",
    )
