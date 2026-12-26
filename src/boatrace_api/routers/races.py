from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_as_of, get_db, get_now_utc, require_auth
from boatrace_api.errors import APIError, COMMON_ERROR_RESPONSES, raise_database_unavailable
from boatrace_api.repositories.races import list_racer_entries
from boatrace_api.routers.stadiums import STADIUMS
from boatrace_api.schemas.common import AsOfCountMeta, AsOfMeta
from boatrace_api.schemas.race import RaceDetailResponse, RaceListResponse, RacerDetail, RacerRace, RacerResponse
from boatrace_api.services.race_detail import get_race_detail_data
from boatrace_api.services.races import list_races_for_date

router = APIRouter(tags=["races"], dependencies=[Depends(require_auth)])


@router.get(
    "/races",
    response_model=RaceListResponse,
    responses={
        400: COMMON_ERROR_RESPONSES[400],
        401: COMMON_ERROR_RESPONSES[401],
        403: COMMON_ERROR_RESPONSES[403],
        503: COMMON_ERROR_RESPONSES[503],
    },
    summary="指定日のレース一覧を取得する",
)
def list_races(
    date: date = Query(..., description="日本時間の開催日 (YYYY-MM-DD)"),
    stadium_number: int | None = Query(
        default=None,
        ge=1,
        le=24,
        description="場番号 (1〜24)",
    ),
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> RaceListResponse:
    try:
        races = list_races_for_date(
            db,
            race_date=date,
            stadium_number=stadium_number,
            as_of=as_of,
        )
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    return RaceListResponse(
        data=races,
        meta=AsOfCountMeta(as_of=as_of, count=len(races)),
    )


@router.get(
    "/races/{race_id}",
    response_model=RaceDetailResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="レース詳細を取得する",
)
def get_race_detail(
    race_id: str,
    now_utc: datetime = Depends(get_now_utc),
    as_of: datetime = Depends(get_as_of),
    db: Session = Depends(get_db),
) -> RaceDetailResponse:
    try:
        detail = get_race_detail_data(db, race_id=race_id, as_of=as_of, include_running=as_of == now_utc)
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if detail is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=f"レース {race_id} は見つかりません。",
        )
    return RaceDetailResponse(
        data=detail,
        meta=AsOfMeta(as_of=as_of),
    )


@router.get(
    "/racers/{racer_number}",
    response_model=RacerResponse,
    responses=COMMON_ERROR_RESPONSES,
    summary="選手名と公開済みの出走レース一覧を取得する",
)
def get_racer(
    racer_number: int,
    db: Session = Depends(get_db),
    as_of: datetime = Depends(get_as_of),
) -> RacerResponse:
    try:
        rows = list_racer_entries(db, racer_number, as_of.replace(tzinfo=None))
    except SQLAlchemyError as exc:
        raise_database_unavailable(exc)
    if not rows:
        raise APIError(status_code=404, code="not_found", message="選手が見つかりません。")
    names = {s.stadium_number: s.stadium_name for s in STADIUMS}
    races = [
        RacerRace(
            race_id=str(row["race_id"]),
            race_date=row["race_date"],
            stadium_number=row["stadium_number"],
            stadium_name=names[row["stadium_number"]],
            race_number=row["race_number"],
        )
        for row in rows
    ]
    return RacerResponse(
        data=RacerDetail(
            racer_number=str(racer_number),
            racer_name=next((r["racer_name"] for r in rows if r["racer_name"]), "—"),
            races=races,
        ),
        meta=AsOfMeta(as_of=as_of),
    )
