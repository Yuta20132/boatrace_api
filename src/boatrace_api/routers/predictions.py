from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES
from boatrace_api.schemas.prediction import (
    PredictionDetailResponse,
    PredictionSummaryResponse,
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
    _ = (as_of, db)
    raise APIError(
        status_code=status.HTTP_404_NOT_FOUND,
        code="not_found",
        message=f"レース {race_id} は見つかりません。",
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
    _ = (limit, as_of, db)
    raise APIError(
        status_code=status.HTTP_404_NOT_FOUND,
        code="not_found",
        message=f"予測 {prediction_id} は見つかりません。",
    )
