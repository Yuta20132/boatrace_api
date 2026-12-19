from fastapi import APIRouter, Depends

from boatrace_api.dependencies import require_auth
from boatrace_api.errors import COMMON_ERROR_RESPONSES
from boatrace_api.schemas.common import CountMeta, Stadium, StadiumListResponse

router = APIRouter(tags=["stadiums"], dependencies=[Depends(require_auth)])

STADIUMS: list[Stadium] = [
    Stadium(stadium_number=1, stadium_name="桐生"),
    Stadium(stadium_number=2, stadium_name="戸田"),
    Stadium(stadium_number=3, stadium_name="江戸川"),
    Stadium(stadium_number=4, stadium_name="平和島"),
    Stadium(stadium_number=5, stadium_name="多摩川"),
    Stadium(stadium_number=6, stadium_name="浜名湖"),
    Stadium(stadium_number=7, stadium_name="蒲郡"),
    Stadium(stadium_number=8, stadium_name="常滑"),
    Stadium(stadium_number=9, stadium_name="津"),
    Stadium(stadium_number=10, stadium_name="三国"),
    Stadium(stadium_number=11, stadium_name="びわこ"),
    Stadium(stadium_number=12, stadium_name="住之江"),
    Stadium(stadium_number=13, stadium_name="尼崎"),
    Stadium(stadium_number=14, stadium_name="鳴門"),
    Stadium(stadium_number=15, stadium_name="丸亀"),
    Stadium(stadium_number=16, stadium_name="児島"),
    Stadium(stadium_number=17, stadium_name="宮島"),
    Stadium(stadium_number=18, stadium_name="徳山"),
    Stadium(stadium_number=19, stadium_name="下関"),
    Stadium(stadium_number=20, stadium_name="若松"),
    Stadium(stadium_number=21, stadium_name="芦屋"),
    Stadium(stadium_number=22, stadium_name="福岡"),
    Stadium(stadium_number=23, stadium_name="唐津"),
    Stadium(stadium_number=24, stadium_name="大村"),
]


@router.get(
    "/stadiums",
    response_model=StadiumListResponse,
    responses={
        401: COMMON_ERROR_RESPONSES[401],
        403: COMMON_ERROR_RESPONSES[403],
    },
    summary="場番号・場名の一覧を取得する",
)
def list_stadiums() -> StadiumListResponse:
    return StadiumListResponse(
        data=STADIUMS,
        meta=CountMeta(count=len(STADIUMS)),
    )
