from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES
from boatrace_api.schemas.analysis import AnalysisResponse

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
    db: Session = Depends(get_db),
) -> AnalysisResponse:
    _ = (as_of, db)
    raise APIError(
        status_code=status.HTTP_404_NOT_FOUND,
        code="not_found",
        message=f"予測 {prediction_id} は見つかりません。",
    )
