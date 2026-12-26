import json
from pathlib import Path

from boatrace_api.main import app

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"

EXPECTED_PATHS = {
    "/api/v1/racers/{racer_number}",
    "/api/v1/health",
    "/api/v1/paper/history",
    "/api/v1/races/{race_id}/paper-predictions",
    "/api/v1/ready",
    "/api/v1/stadiums",
    "/api/v1/races",
    "/api/v1/races/{race_id}",
    "/api/v1/races/{race_id}/predictions",
    "/api/v1/predictions/{prediction_id}",
    "/api/v1/predictions/{prediction_id}/analysis",
    "/api/v1/predictions/{prediction_id}/evidence",
    "/api/v1/races/{race_id}/odds",
    "/api/v1/races/{race_id}/result",
}


def test_openapi_file_is_up_to_date() -> None:
    saved = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    assert saved == app.openapi()


def test_openapi_paths_and_error_responses() -> None:
    schema = app.openapi()
    paths = schema["paths"]
    assert set(paths.keys()) == EXPECTED_PATHS

    for path, path_item in paths.items():
        for method, operation in path_item.items():
            assert method == "get", f"Unexpected method {method} on {path}"
            responses = operation["responses"]
            assert "422" not in responses, f"422 should be mapped to 400 on {path}"

    assert "400" in paths["/api/v1/races"]["get"]["responses"]
    assert "400" in paths["/api/v1/predictions/{prediction_id}"]["get"]["responses"]
    assert "503" in paths["/api/v1/ready"]["get"]["responses"]
