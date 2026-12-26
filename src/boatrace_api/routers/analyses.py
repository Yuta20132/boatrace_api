from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, get_now_utc, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.schemas.analysis import AnalysisMeta, AnalysisResponse
from boatrace_api.services.predictions import get_prediction_analysis as load_prediction_analysis

router = APIRouter(tags=["analyses"], dependencies=[Depends(require_auth)])


@router.get(
    "/predictions/{prediction_id}/analysis",
    response_model=AnalysisResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="指定予測の公開済み解説または生成状態を取得する",
)
def get_prediction_analysis(
    prediction_id: str,
    as_of: datetime = Depends(get_as_of),
    now_utc: datetime = Depends(get_now_utc),
    db: Session = Depends(get_db),
) -> AnalysisResponse:
    try:
        analysis = load_prediction_analysis(db, prediction_id=prediction_id, as_of=as_of, include_running=as_of == now_utc)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if analysis is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"予測 {prediction_id} は見つかりません。",
        )
    data, retry_after_seconds = analysis
    if as_of < now_utc:
        retry_after_seconds = None
    return AnalysisResponse(
        data=data,
        meta=AnalysisMeta(as_of=as_of, retry_after_seconds=retry_after_seconds),
    )
