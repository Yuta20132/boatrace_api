import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from boatrace_api.schemas.analysis import AnalysisResponse
from boatrace_api.schemas.common import ErrorResponse, StadiumListResponse
from boatrace_api.schemas.odds import OddsResponse
from boatrace_api.schemas.prediction import (
    EvidenceListResponse,
    PredictionDetailResponse,
    PredictionSummaryResponse,
)
from boatrace_api.schemas.race import RaceDetailResponse, RaceListResponse
from boatrace_api.schemas.result import ResultResponse

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

FIXTURE_MODELS: list[tuple[str, type[BaseModel]]] = [
    ("stadiums.json", StadiumListResponse),
    ("races_list.json", RaceListResponse),
    ("race_detail.json", RaceDetailResponse),
    ("race_predictions.json", PredictionSummaryResponse),
    ("prediction_detail.json", PredictionDetailResponse),
    ("analysis_running.json", AnalysisResponse),
    ("analysis_ready.json", AnalysisResponse),
    ("evidence.json", EvidenceListResponse),
    ("odds.json", OddsResponse),
    ("result.json", ResultResponse),
    ("error_invalid_parameter.json", ErrorResponse),
]


@pytest.mark.parametrize(("filename", "model_cls"), FIXTURE_MODELS)
def test_fixture_matches_schema(filename: str, model_cls: type[BaseModel]) -> None:
    raw = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    parsed = model_cls.model_validate(raw)
    assert parsed.model_dump(mode="json") == raw
