from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.schemas.common import AsOfMeta
from boatrace_api.schemas.odds import OddsResponse
from boatrace_api.services.odds import get_race_odds_data

router = APIRouter(tags=["odds"], dependencies=[Depends(require_auth)])


@router.get(
    "/races/{race_id}/odds",
    response_model=OddsResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="参照時刻までの最新3連単オッズを取得する",
)
def get_race_odds(
    race_id: str,
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> OddsResponse:
    try:
        odds = get_race_odds_data(db, race_id=race_id, as_of=as_of)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if odds is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"レース {race_id} は見つかりません。",
        )
    return OddsResponse(
        data=odds,
        meta=AsOfMeta(as_of=as_of),
    )
