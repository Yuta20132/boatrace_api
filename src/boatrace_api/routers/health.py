from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES
from boatrace_api.schemas.common import (
    HealthData,
    HealthMeta,
    HealthResponse,
    ReadyData,
    ReadyResponse,
)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="プロセスの稼働状態を確認する",
)
def get_health(
    now_utc: datetime = Depends(get_now_utc),
) -> HealthResponse:
    return HealthResponse(
        data=HealthData(status="ok"),
        meta=HealthMeta(checked_at_utc=now_utc),
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: COMMON_ERROR_RESPONSES[503]},
    summary="DB疎通を含む稼働準備状態を確認する",
)
def get_ready(
    db: Session = Depends(get_db),
    now_utc: datetime = Depends(get_now_utc),
) -> ReadyResponse:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise APIError(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_unavailable",
            message="データベースに接続できません。",
        ) from exc
    return ReadyResponse(
        data=ReadyData(status="ready", database="ok"),
        meta=HealthMeta(checked_at_utc=now_utc),
    )
