from pydantic import Field

from boatrace_api.schemas.common import ApiModel, AsOfMeta, PredictionStatus, UtcDatetime


class TrifectaItem(ApiModel):
    combination: tuple[int, int, int] = Field(..., examples=[[1, 3, 2]])
    probability: float = Field(..., ge=0.0, le=1.0, examples=[0.084])


class PredictionSummaryData(ApiModel):
    race_id: str = Field(..., examples=["48201"])
    prediction_id: str | None = Field(default=None, examples=["pred_001"])
    run_id: str | None = Field(default=None, examples=["v001_baseline_20261219_010000"])
    prediction_at_utc: UtcDatetime | None = None
    published_at_utc: UtcDatetime | None = None
    status: PredictionStatus


class PredictionSummaryResponse(ApiModel):
    data: PredictionSummaryData
    meta: AsOfMeta


class PredictionDetailData(ApiModel):
    second_place_probabilities: list[float] | None = None
    third_place_probabilities: list[float] | None = None
    before_exhibition_first: list[float] | None = None
    top_five_hits: int | None = None
    evaluated_races: int | None = None
    race_id: str = Field(..., examples=["48201"])
    prediction_id: str = Field(..., examples=["pred_001"])
    run_id: str = Field(..., examples=["v001_baseline_20261219_010000"])
    prediction_at_utc: UtcDatetime
    published_at_utc: UtcDatetime
    first_place_probabilities: list[float] = Field(..., min_length=6, max_length=6)
    trifectas: list[TrifectaItem]


class TrifectaListMeta(AsOfMeta):
    total: int = Field(..., ge=0, examples=[120])
    limit: int = Field(..., ge=1, le=120, examples=[120])


class PredictionDetailResponse(ApiModel):
    data: PredictionDetailData
    meta: TrifectaListMeta


class EvidenceItem(ApiModel):
    evidence_id: str = Field(..., examples=["e1"])
    metric: str = Field(..., examples=["exhibition_time_sec"])
    entry_number: int | None = Field(default=None, ge=1, le=6, examples=[1])
    value: float | str | bool | None = Field(default=None, examples=[6.72])
    unit: str | None = Field(default=None, examples=["sec"])
    source_table: str = Field(..., examples=["entry_previews"])
    fetch_id: str = Field(..., examples=["900101"])
    available_at_utc: UtcDatetime


class EvidenceListData(ApiModel):
    prediction_id: str = Field(..., examples=["pred_001"])
    items: list[EvidenceItem]


class EvidenceListResponse(ApiModel):
    data: EvidenceListData
    meta: AsOfMeta
