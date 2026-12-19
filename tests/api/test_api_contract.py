from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from boatrace_api.config import get_settings
from boatrace_api.database import dispose_engine
from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 36, 0, tzinfo=UTC)


class FakeResult:
    def mappings(self) -> "FakeResult":
        return self

    def first(self) -> None:
        return None

    def all(self) -> list[object]:
        return []

    def __iter__(self) -> object:
        return iter(())


class FakeSessionOK:
    def execute(self, _stmt: object, _params: object = None) -> FakeResult:
        return FakeResult()


class FakeSessionDown:
    def execute(self, _stmt: object, _params: object = None) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    app.dependency_overrides[get_db] = lambda: FakeSessionOK()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "data": {"status": "ok"},
        "meta": {"checked_at_utc": "2026-12-19T11:36:00Z"},
    }


def test_ready_ok(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {
        "data": {"status": "ready", "database": "ok"},
        "meta": {"checked_at_utc": "2026-12-19T11:36:00Z"},
    }


def test_ready_db_unavailable(client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: FakeSessionDown()
    response = client.get("/api/v1/ready", headers={"X-Request-ID": "req_db_down"})
    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "データベースに接続できません。",
            "request_id": "req_db_down",
        }
    }


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/races?date=2026-12-19",
        "/api/v1/races/48201",
        "/api/v1/races/48201/odds",
        "/api/v1/races/48201/result",
        "/api/v1/races/48201/predictions",
        "/api/v1/predictions/pred_001",
        "/api/v1/predictions/pred_001/analysis",
        "/api/v1/predictions/pred_001/evidence",
    ],
)
def test_data_routes_db_unavailable_return_503(client: TestClient, url: str) -> None:
    app.dependency_overrides[get_db] = lambda: FakeSessionDown()
    response = client.get(url, headers={"X-Request-ID": "req_db_down"})
    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "データベースに接続できません。",
            "request_id": "req_db_down",
        }
    }
    assert "data" not in response.json()


def test_list_races_unreachable_database_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", "1")
    monkeypatch.setenv("DB_NAME", "boatrace_api_test")
    monkeypatch.setenv("DB_USER", "boatrace_test")
    monkeypatch.setenv("DB_PASSWORD", "boatrace_test")
    get_settings.cache_clear()
    dispose_engine()
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    try:
        with TestClient(app) as test_client:
            response = test_client.get(
                "/api/v1/races?date=2026-12-19",
                headers={"X-Request-ID": "req_db_down"},
            )
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "database_unavailable"
        assert "data" not in response.json()
    finally:
        app.dependency_overrides.clear()
        dispose_engine()
        get_settings.cache_clear()


def test_stadiums(client: TestClient) -> None:
    response = client.get("/api/v1/stadiums")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"] == {"count": 24}
    assert body["data"][-1] == {"stadium_number": 24, "stadium_name": "大村"}


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/races?date=2026-99-99",
        "/api/v1/races?date=2026-12-19&stadium_number=25",
        "/api/v1/races?date=2026-12-19&as_of=2026-12-19T11:37:00Z",
        "/api/v1/races?date=2026-12-19&as_of=2026-12-19T11:35:00",
        "/api/v1/predictions/pred_001?limit=0",
        "/api/v1/predictions/pred_001?limit=121",
    ],
)
def test_invalid_parameters_return_400(client: TestClient, url: str) -> None:
    response = client.get(url, headers={"X-Request-ID": "req_001"})
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "invalid_parameter"
    assert body["error"]["request_id"] == "req_001"
    assert body["error"]["message"]


def test_not_found_error_format(client: TestClient) -> None:
    response = client.get("/api/v1/races/48201", headers={"X-Request-ID": "req_404"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "レース 48201 は見つかりません。",
            "request_id": "req_404",
        }
    }
