from datetime import date

from pydantic import Field

from boatrace_api.schemas.analysis import AnalysisData
from boatrace_api.schemas.common import (
    ApiModel,
    AsOfCountMeta,
    AsOfMeta,
    PredictionStatus,
    RaceStatus,
    UtcDatetime,
)
from boatrace_api.schemas.prediction import TrifectaItem


class RaceSummary(ApiModel):
    race_id: str = Field(..., examples=["48201"])
    race_date: date = Field(..., examples=["2026-12-19"])
    stadium_number: int = Field(..., ge=1, le=24, examples=[24])
    race_number: int = Field(..., ge=1, le=12, examples=[12])
    closed_at_utc: UtcDatetime
    race_status: RaceStatus
    prediction_status: PredictionStatus


class RaceListResponse(ApiModel):
    data: list[RaceSummary]
    meta: AsOfCountMeta


class RaceInfo(RaceSummary):
    title: str | None = Field(default=None, examples=["優勝戦"])
    distance_m: int | None = Field(default=None, ge=0, examples=[1800])


class RaceEntry(ApiModel):
    entry_number: int = Field(..., ge=1, le=6)
    racer_number: str | None = None
    racer_name: str | None = None
    average_st: float | None = None
    exhibition_time_sec: float | None = None
    exhibition_st: float | None = None
    exhibition_course: int | None = Field(default=None, ge=1, le=6)


class RaceWeather(ApiModel):
    wind_speed_mps: float | None = None
    wave_height_cm: float | None = None
    water_temperature_c: float | None = None


class RaceConditions(ApiModel):
    is_fixed_entry: bool = False
    has_stabilizer: bool = False
    is_cancelled: bool = False
    withdrawn_entries: list[int] = Field(default_factory=list)


class RaceDetailPrediction(ApiModel):
    prediction_id: str = Field(..., examples=["pred_001"])
    run_id: str = Field(..., examples=["v001_baseline_20261219_010000"])
    prediction_at_utc: UtcDatetime
    published_at_utc: UtcDatetime
    top_trifectas: list[TrifectaItem] = Field(..., max_length=5)


class RaceDetailData(ApiModel):
    race: RaceInfo
    entries: list[RaceEntry]
    weather: RaceWeather | None = None
    conditions: RaceConditions
    prediction: RaceDetailPrediction | None = None
    analysis: AnalysisData | None = None
    warnings: list[str] = Field(default_factory=list)


class RaceDetailResponse(ApiModel):
    data: RaceDetailData
    meta: AsOfMeta


class RacerRace(ApiModel):
    race_id: str
    race_date: date
    stadium_number: int
    stadium_name: str
    race_number: int


class RacerDetail(ApiModel):
    racer_number: str
    racer_name: str
    races: list[RacerRace]


class RacerResponse(ApiModel):
    data: RacerDetail
    meta: AsOfMeta
