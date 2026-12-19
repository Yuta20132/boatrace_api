from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app
from boatrace_api.schemas.race import RaceListResponse
from tests.conftest import insert_fetch, insert_program, insert_race, insert_race_result

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 36, 0, tzinfo=UTC)


@pytest.fixture
def list_client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _seed_race_day(session: Session) -> None:
    insert_fetch(session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_race(session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_race(session, race_id=48101, race_date="2026-12-19", stadium_number=12, race_number=1)
    insert_program(
        session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    insert_program(
        session,
        race_id=48101,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 3, 10, tzinfo=UTC),
    )
    session.commit()


def test_published_races_are_listed(list_client: TestClient, db_session: Session) -> None:
    _seed_race_day(db_session)
    response = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=24")
    assert response.status_code == 200
    body = response.json()
    parsed = RaceListResponse.model_validate(body)
    assert parsed.meta.count == 1
    assert body == {
        "data": [
            {
                "race_id": "48201",
                "race_date": "2026-12-19",
                "stadium_number": 24,
                "race_number": 12,
                "closed_at_utc": "2026-12-19T11:40:00Z",
                "race_status": "open",
                "prediction_status": "pending",
            }
        ],
        "meta": {"as_of": "2026-12-19T11:36:00Z", "count": 1},
    }


def test_non_race_day_returns_empty_array(list_client: TestClient, db_session: Session) -> None:
    _seed_race_day(db_session)
    response = list_client.get("/api/v1/races?date=2026-12-18")
    assert response.status_code == 200
    assert response.json() == {
        "data": [],
        "meta": {"as_of": "2026-12-19T11:36:00Z", "count": 0},
    }


def test_stadium_filter(list_client: TestClient, db_session: Session) -> None:
    _seed_race_day(db_session)
    unfiltered = list_client.get("/api/v1/races?date=2026-12-19")
    filtered = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=24")
    assert unfiltered.status_code == 200
    assert filtered.status_code == 200
    assert [item["race_id"] for item in unfiltered.json()["data"]] == ["48101", "48201"]
    assert [item["stadium_number"] for item in filtered.json()["data"]] == [24]


def test_unpublished_rows_are_excluded_from_list(
    list_client: TestClient, db_session: Session
) -> None:
    insert_race(db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_fetch(db_session, fetch_id=10, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=10,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    insert_fetch(db_session, fetch_id=11, available_at_utc=None)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=11,
        closed_at_utc=datetime(2026, 12, 19, 12, 10, tzinfo=UTC),
    )
    db_session.commit()

    response = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=24")
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data) == 1
    assert data[0]["closed_at_utc"] == "2026-12-19T11:40:00Z"
    assert data[0]["prediction_status"] == "pending"


def test_closed_race_without_result_stays_closed(
    list_client: TestClient, db_session: Session
) -> None:
    _seed_race_day(db_session)
    response = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=12")
    assert response.status_code == 200
    assert response.json()["data"][0]["race_id"] == "48101"
    assert response.json()["data"][0]["race_status"] == "closed"


def test_published_result_marks_race_finished(
    list_client: TestClient, db_session: Session
) -> None:
    _seed_race_day(db_session)
    insert_fetch(
        db_session, fetch_id=2, available_at_utc=datetime(2026, 12, 19, 11, 30, tzinfo=UTC)
    )
    insert_race_result(
        db_session, race_id=48101, fetch_id=2, technique_label="逃げ", result_status="finished"
    )
    db_session.commit()

    finished = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=12")
    before_result = list_client.get(
        "/api/v1/races",
        params={
            "date": "2026-12-19",
            "stadium_number": 12,
            "as_of": "2026-12-19T11:20:00Z",
        },
    )
    assert finished.json()["data"][0]["race_status"] == "finished"
    assert before_result.json()["data"][0]["race_status"] == "closed"


def test_unpublished_result_does_not_mark_race_finished(
    list_client: TestClient, db_session: Session
) -> None:
    _seed_race_day(db_session)
    insert_fetch(db_session, fetch_id=2, available_at_utc=None)
    insert_race_result(
        db_session, race_id=48101, fetch_id=2, technique_label="逃げ", result_status="finished"
    )
    db_session.commit()

    response = list_client.get("/api/v1/races?date=2026-12-19&stadium_number=12")
    assert response.json()["data"][0]["race_status"] == "closed"
