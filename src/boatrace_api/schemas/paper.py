from datetime import date
from typing import Literal

from pydantic import Field

from boatrace_api.schemas.analysis import AnalysisData
from boatrace_api.schemas.common import ApiModel, AsOfCountMeta, UtcDatetime
from boatrace_api.schemas.prediction import PredictionDetailData

Strategy = Literal["4-B", "at_least_two", "all_three"]
Family = Literal["fixed", "quarterly"]
Action = Literal["buy", "outside_rule", "tie", "tailwind", "wind_3"]


class Decision(ApiModel):
    ticket: str | None = Field(pattern=r"^[1-6]-[1-6]-[1-6]$")
    votes: int = Field(ge=1, le=8)
    band12: int = Field(ge=0, le=8)
    band10: int = Field(ge=0, le=8)
    a_class: int = Field(ge=0, le=6)
    gap: float = Field(ge=0)
    matches: dict[Literal["4-B", "4-C", "7-A"], bool]
    blocked: Literal["tie", "tailwind", "wind_3"] | None
    decisions: dict[Strategy, Action]


class PaperPrediction(ApiModel):
    family: Family
    prediction: PredictionDetailData
    decision: Decision
    stakes_yen: dict[Strategy, int]
    analysis: AnalysisData


class ComparisonResponse(ApiModel):
    data: list[PaperPrediction]
    meta: AsOfCountMeta


class PaperEntry(ApiModel):
    race_id: str
    race_date: date
    stadium_number: int
    race_number: int
    prediction_id: str
    published_at_utc: UtcDatetime
    family: Family
    strategy: Strategy
    action: Action
    ticket: str | None
    stake_yen: int
    settled_at_utc: UtcDatetime | None = None
    outcome: Literal["hit", "miss", "refund"] | None = None
    returned_yen: int | None = None
    net_yen: int | None = None


class Totals(ApiModel):
    strategy: Strategy
    skipped: int = 0
    bets: int = 0
    pending: int = 0
    hits: int = 0
    refunds: int = 0
    stake_yen: int = 0
    settled_stake_yen: int = 0
    returned_yen: int = 0
    net_yen: int = 0
    roi_pct: float | None = None


class HistoryResponse(ApiModel):
    data: list[PaperEntry]
    totals: list[Totals]
    meta: AsOfCountMeta
