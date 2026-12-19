from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES
from boatrace_api.schemas.result import ResultResponse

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
) -> ResultResponse:
    _ = db
    raise APIError(
        status_code=status.HTTP_404_NOT_FOUND,
        code="not_found",
        message=f"レース {race_id} は見つかりません。",
    )
