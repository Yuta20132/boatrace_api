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


class FrameStats(ApiModel):
    entry_number: int
    starts: int = 0
    points: int = 0
    top_two: int = 0
    top_three: int = 0
    wins: dict[str, int] = Field(default_factory=dict)


class MeetingStart(ApiModel):
    race_date: date
    race_number: int
    entry_number: int
    finish: str
    course: int | None
    st: float | None


class Standing(ApiModel):
    ranking: int | None
    score_rate: float | None
    points: int | None
    penalty_points: int | None
    stage_label: str | None
    remarks: str | None


class CourseStats(ApiModel):
    inside: int = 0
    second: int = 0
    escapes: int = 0
    allowed: int = 0
    passed: int = 0
    swept: int = 0
    swept_passed: int = 0


class RecentStart(MeetingStart):
    st_rank: int | None
    exhibition_st: float | None


class WaterRecord(ApiModel):
    starts: int = 0
    wins: int = 0
    seconds: int = 0
    thirds: int = 0


class TidePoint(ApiModel):
    station_code: str
    datum: str | None
    tide_kind: str
    target_at_utc: UtcDatetime
    height_cm: float


class RaceEntry(ApiModel):
    water_records: dict[str, WaterRecord] | None = None
    course_stats: CourseStats | None = None
    recent_starts: list[RecentStart] | None = None
    standings: list[Standing] | None = None
    inspection_time: float | None = None
    inspection_rank: int | None = None
    inspection_count: int | None = None
    racer_comment: str | None = None
    lap_time_sec: float | None = None
    half_lap_time_sec: float | None = None
    turn_time_sec: float | None = None
    straight_time_sec: float | None = None
    exhibition_rating: float | None = None
    exhibition_rating_mark: str | None = None
    rating_max: int | None = None
    start_type: str | None = None
    motor_rating: str | None = None
    acceleration_rating: str | None = None
    straight_rating: str | None = None
    turn_rating: str | None = None
    acceleration_turn_rating: str | None = None
    approach_rating: str | None = None
    pit_exit_rating: str | None = None
    frame_stats: list[FrameStats] | None = None
    meeting_starts: list[MeetingStart] | None = None
    entry_number: int = Field(..., ge=1, le=6)
    racer_number: str | None = None
    racer_name: str | None = None
    rank_label: str | None = None
    branch_label: str | None = None
    age: int | None = None
    weight_kg: float | None = None
    flying_count: int | None = None
    late_count: int | None = None
    national_win_rate: float | None = None
    national_top_2_percent: float | None = None
    national_top_3_percent: float | None = None
    local_win_rate: float | None = None
    local_top_2_percent: float | None = None
    local_top_3_percent: float | None = None
    motor_number: int | None = None
    motor_top_2_percent: float | None = None
    motor_top_3_percent: float | None = None
    boat_number: int | None = None
    boat_top_2_percent: float | None = None
    boat_top_3_percent: float | None = None
    exhibition_weight_kg: float | None = None
    weight_adjustment_kg: float | None = None
    tilt_deg: float | None = None
    parts_changed_count: int | None = None
    average_st: float | None = None
    exhibition_time_sec: float | None = None
    exhibition_st: float | None = None
    exhibition_course: int | None = Field(default=None, ge=1, le=6)


class RaceWeather(ApiModel):
    weather_label: str | None = None
    relative_wind_direction: str | None = None
    air_temperature_c: float | None = None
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
    tides: list[TidePoint] | None = None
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
