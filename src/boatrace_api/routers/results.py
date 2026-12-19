from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.schemas.result import ResultMeta, ResultResponse
from boatrace_api.services.results import get_race_result_data

router = APIRouter(tags=["results"], dependencies=[Depends(require_auth)])


@router.get(
    "/races/{race_id}/result",
    response_model=ResultResponse,
    responses={
        401: COMMON_ERROR_RESPONSES[401],
        403: COMMON_ERROR_RESPONSES[403],
        404: COMMON_ERROR_RESPONSES[404],
        503: COMMON_ERROR_RESPONSES[503],
    },
    summary="レースの確定結果を取得する",
)
def get_race_result(
    race_id: str,
    db: Session = Depends(get_db),
    now_utc: datetime = Depends(get_now_utc),
) -> ResultResponse:
    try:
        result = get_race_result_data(db, race_id=race_id)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if result is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"レース {race_id} は見つかりません。",
        )
    return ResultResponse(
        data=result,
        meta=ResultMeta(checked_at_utc=now_utc),
    )
