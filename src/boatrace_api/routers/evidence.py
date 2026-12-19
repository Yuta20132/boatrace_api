from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES
from boatrace_api.schemas.prediction import EvidenceListResponse

router = APIRouter(tags=["evidence"], dependencies=[Depends(require_auth)])


@router.get(
    "/predictions/{prediction_id}/evidence",
    response_model=EvidenceListResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="指定予測の解説に使った根拠一覧を取得する",
)
def get_prediction_evidence(
    prediction_id: str,
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> EvidenceListResponse:
    _ = (as_of, db)
    raise APIError(
        status_code=status.HTTP_404_NOT_FOUND,
        code="not_found",
        message=f"予測 {prediction_id} は見つかりません。",
    )
