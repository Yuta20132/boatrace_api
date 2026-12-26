from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, get_now_utc, require_auth
from boatrace_api.errors import (
    APIError,
    COMMON_ERROR_RESPONSES,
    raise_database_unavailable,
)
from boatrace_api.schemas.common import AsOfCountMeta
from boatrace_api.schemas.paper import ComparisonResponse, HistoryResponse, Strategy
from boatrace_api.services.paper import compare, history

router = APIRouter(tags=["paper"], dependencies=[Depends(require_auth)])


@router.get(
    "/races/{race_id}/paper-predictions",
    responses=COMMON_ERROR_RESPONSES,
    summary="大村の固定版・四半期版の公開予測、仮想購入判定、解説を比較する",
)
def paper_predictions(
    race_id: str,
    now_utc: datetime = Depends(get_now_utc),
    limit: int = Query(5, ge=1, le=120),
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> ComparisonResponse:
    try:
        items = compare(db, race_id, as_of, limit, include_running=as_of == now_utc)
    except (SQLAlchemyError, ValueError) as exc:
        raise_database_unavailable(exc)
    if items is None:
        raise APIError(
            status_code=404, code="not_found", message="レースが見つかりません。"
        )
    return ComparisonResponse(
        data=items, meta=AsOfCountMeta(count=len(items), as_of=as_of)
    )


@router.get(
    "/paper/history",
    responses=COMMON_ERROR_RESPONSES,
    summary="開催日（日本時間）で仮想購入・見送り履歴と戦略別の精算済み収支を取得する",
)
def paper_history(
    start_date: date,
    end_date: date,
    strategy: Strategy | None = None,
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> HistoryResponse:
    if not 0 <= (end_date - start_date).days < 366:
        raise APIError(
            status_code=400,
            code="invalid_parameter",
            message="開催期間は1〜366日で指定してください。",
        )
    try:
        items, totals = history(db, start_date, end_date, as_of, strategy)
    except (SQLAlchemyError, ValueError) as exc:
        raise_database_unavailable(exc)
    return HistoryResponse(
        data=items, totals=totals, meta=AsOfCountMeta(count=len(items), as_of=as_of)
    )
