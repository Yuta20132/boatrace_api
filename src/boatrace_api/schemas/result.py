from pydantic import Field

from boatrace_api.schemas.common import ApiModel, ResultStatus, UtcDatetime


class EntryResult(ApiModel):
    entry_number: int = Field(..., ge=1, le=6)
    finish_order: int | None = Field(default=None, ge=1, le=6)
    start_timing: float | None = None
    race_time_sec: float | None = None
    course: int | None = Field(default=None, ge=1, le=6)
    status_code: str | None = None


class PayoutItem(ApiModel):
    bet_type: str = Field(..., examples=["trifecta"])
    combination: str = Field(..., examples=["1-3-2"])
    payout_yen: int = Field(..., ge=0, examples=[1140])
    popularity: int | None = Field(default=None, ge=1, examples=[3])


class ResultData(ApiModel):
    race_id: str = Field(..., examples=["48201"])
    status: ResultStatus
    winning_technique: str | None = Field(default=None, examples=["逃げ"])
    confirmed_at_utc: UtcDatetime | None = None
    entries: list[EntryResult] = Field(default_factory=list)
    payouts: list[PayoutItem] = Field(default_factory=list)
    refund_entries: list[int] = Field(default_factory=list)


class ResultMeta(ApiModel):
    checked_at_utc: UtcDatetime


class ResultResponse(ApiModel):
    data: ResultData
    meta: ResultMeta
