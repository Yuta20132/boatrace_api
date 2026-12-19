from pydantic import Field

from boatrace_api.schemas.common import AnalysisStatus, ApiModel, AsOfMeta, UtcDatetime


class AnalysisObservation(ApiModel):
    text: str = Field(..., examples=["1号艇の通常展示タイムは6.72秒です。"])
    evidence_ids: list[str] = Field(default_factory=list, examples=[["e1"]])


class AnalysisPayload(ApiModel):
    summary: str = Field(..., examples=["3連単の予測確率は1-3-2が最も高く、8.4%です。"])
    observations: list[AnalysisObservation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AnalysisData(ApiModel):
    analysis_id: str | None = Field(default=None, examples=["ana_001"])
    prediction_id: str = Field(..., examples=["pred_001"])
    status: AnalysisStatus
    published_at_utc: UtcDatetime | None = None
    payload: AnalysisPayload | None = None


class AnalysisMeta(AsOfMeta):
    retry_after_seconds: int | None = Field(default=None, ge=1, examples=[5])


class AnalysisResponse(ApiModel):
    data: AnalysisData
    meta: AnalysisMeta
