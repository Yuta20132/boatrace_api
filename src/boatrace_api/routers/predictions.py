from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.schemas.common import AsOfMeta
from boatrace_api.schemas.prediction import (
    PredictionDetailResponse,
    PredictionSummaryResponse,
    TrifectaListMeta,
)
from boatrace_api.services.predictions import (
    get_prediction_detail as load_prediction_detail,
    get_race_prediction_summary as load_race_prediction_summary,
)

router = APIRouter(tags=["predictions"], dependencies=[Depends(require_auth)])


@router.get(
    "/races/{race_id}/predictions",
    response_model=PredictionSummaryResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="レースの有効な予測概要を取得する",
)
def get_race_prediction_summary(
    race_id: str,
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> PredictionSummaryResponse:
    try:
        summary = load_race_prediction_summary(db, race_id=race_id, as_of=as_of)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if summary is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"レース {race_id} は見つかりません。",
        )
    return PredictionSummaryResponse(
        data=summary,
        meta=AsOfMeta(as_of=as_of),
    )


@router.get(
    "/predictions/{prediction_id}",
    response_model=PredictionDetailResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="予測IDに紐づく3連単・1着確率を取得する",
)
def get_prediction_detail(
    prediction_id: str,
    limit: int = Query(
        default=120,
        ge=1,
        le=120,
        description="取得する3連単の組数 (1〜120)",
    ),
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> PredictionDetailResponse:
    try:
        detail = load_prediction_detail(db, prediction_id=prediction_id, as_of=as_of, limit=limit)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if detail is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"予測 {prediction_id} は見つかりません。",
        )
    data, total = detail
    return PredictionDetailResponse(
        data=data,
        meta=TrifectaListMeta(as_of=as_of, total=total, limit=limit),
    )
