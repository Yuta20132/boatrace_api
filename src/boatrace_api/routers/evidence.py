from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.schemas.common import AsOfMeta
from boatrace_api.schemas.prediction import EvidenceListResponse
from boatrace_api.services.predictions import get_prediction_evidence as load_prediction_evidence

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
    try:
        evidence = load_prediction_evidence(db, prediction_id=prediction_id, as_of=as_of)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if evidence is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"予測 {prediction_id} は見つかりません。",
        )
    return EvidenceListResponse(
        data=evidence,
        meta=AsOfMeta(as_of=as_of),
    )
