from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer


def _serialize_utc_datetime(value: datetime) -> str:
    dt_utc = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return dt_utc.isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(_serialize_utc_datetime, return_type=str)]

RaceStatus = Literal["scheduled", "open", "closed", "finished", "cancelled"]
PredictionStatus = Literal["pending", "ready", "unavailable"]
AnalysisStatus = Literal["pending", "running", "ready", "fallback", "failed"]
ResultStatus = Literal["pending", "confirmed", "cancelled"]


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorDetail(ApiModel):
    code: str = Field(..., examples=["invalid_parameter"])
    message: str = Field(..., examples=["limitは1〜120で指定してください。"])
    request_id: str = Field(..., examples=["req_001"])


class ErrorResponse(ApiModel):
    error: ErrorDetail


class AsOfMeta(ApiModel):
    as_of: UtcDatetime


class CountMeta(ApiModel):
    count: int = Field(..., ge=0)


class AsOfCountMeta(AsOfMeta):
    count: int = Field(..., ge=0)


class HealthData(ApiModel):
    status: Literal["ok"] = "ok"


class HealthMeta(ApiModel):
    checked_at_utc: UtcDatetime


class HealthResponse(ApiModel):
    data: HealthData
    meta: HealthMeta


class ReadyData(ApiModel):
    status: Literal["ready"] = "ready"
    database: Literal["ok"] = "ok"


class ReadyResponse(ApiModel):
    data: ReadyData
    meta: HealthMeta


class Stadium(ApiModel):
    stadium_number: int = Field(..., ge=1, le=24, examples=[24])
    stadium_name: str = Field(..., examples=["大村"])


class StadiumListResponse(ApiModel):
    data: list[Stadium]
    meta: CountMeta
