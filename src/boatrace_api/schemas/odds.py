from pydantic import Field

from boatrace_api.schemas.common import ApiModel, AsOfMeta, UtcDatetime


class TrifectaOddsItem(ApiModel):
    combination: tuple[int, int, int] = Field(..., examples=[[1, 3, 2]])
    odds: float | None = Field(default=None, ge=0.0, examples=[11.4])


class OddsData(ApiModel):
    race_id: str = Field(..., examples=["48201"])
    fetch_id: str | None = Field(default=None, examples=["900201"])
    is_closing: bool = False
    updated_at_utc: UtcDatetime | None = None
    available_at_utc: UtcDatetime | None = None
    trifectas: list[TrifectaOddsItem] = Field(default_factory=list)


class OddsResponse(ApiModel):
    data: OddsData
    meta: AsOfMeta
