from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app
from boatrace_api.schemas.odds import OddsResponse
from tests.conftest import (
    insert_entry,
    insert_fetch,
    insert_odds_snapshot,
    insert_program,
    insert_race,
    insert_trifecta_odds,
)

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 36, 0, tzinfo=UTC)


@pytest.fixture
def odds_client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _seed_race(session: Session) -> None:
    insert_race(session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    for entry_number in range(1, 7):
        insert_entry(session, race_id=48201, entry_number=entry_number)
    insert_fetch(session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_program(
        session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )


def test_published_odds_join_same_fetch(odds_client: TestClient, db_session: Session) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=900201, available_at_utc=datetime(2026, 12, 19, 11, 35, 15, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900201,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, tzinfo=UTC),
        is_closing=False,
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900201,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=11.4,
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900201,
        first_entry=1,
        second_entry=2,
        third_entry=3,
        odds=12.1,
    )
    # Same race, different fetch: must not mix into the selected snapshot.
    insert_fetch(db_session, fetch_id=900100, available_at_utc=datetime(2026, 12, 19, 11, 20, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900100,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 20, tzinfo=UTC),
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900100,
        first_entry=2,
        second_entry=1,
        third_entry=3,
        odds=99.9,
    )
    db_session.commit()

    response = odds_client.get("/api/v1/races/48201/odds")
    assert response.status_code == 200
    body = response.json()
    OddsResponse.model_validate(body)
    assert body["data"]["fetch_id"] == "900201"
    assert body["data"]["is_closing"] is False
    assert body["data"]["updated_at_utc"] == "2026-12-19T11:35:00Z"
    assert body["data"]["available_at_utc"] == "2026-12-19T11:35:15Z"
    assert body["data"]["trifectas"] == [
        {"combination": [1, 2, 3], "odds": 12.1},
        {"combination": [1, 3, 2], "odds": 11.4},
    ]
    assert body["meta"] == {"as_of": "2026-12-19T11:36:00Z"}


def test_unpublished_odds_are_excluded(odds_client: TestClient, db_session: Session) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=900201, available_at_utc=datetime(2026, 12, 19, 11, 35, 15, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900201,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, tzinfo=UTC),
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900201,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=11.4,
    )
    insert_fetch(db_session, fetch_id=900299, available_at_utc=None)
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900299,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, 50, tzinfo=UTC),
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900299,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=8.8,
    )
    db_session.commit()

    response = odds_client.get("/api/v1/races/48201/odds")
    assert response.status_code == 200
    assert response.json()["data"]["fetch_id"] == "900201"
    assert response.json()["data"]["trifectas"] == [{"combination": [1, 3, 2], "odds": 11.4}]


def test_closing_odds_are_hidden_before_deadline(
    odds_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=900201, available_at_utc=datetime(2026, 12, 19, 11, 35, 15, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900201,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, tzinfo=UTC),
        is_closing=False,
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900201,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=11.4,
    )
    insert_fetch(db_session, fetch_id=900250, available_at_utc=datetime(2026, 12, 19, 11, 35, 40, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900250,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, 40, tzinfo=UTC),
        is_closing=True,
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900250,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=10.0,
    )
    db_session.commit()

    before_close = odds_client.get("/api/v1/races/48201/odds")
    assert before_close.status_code == 200
    assert before_close.json()["data"]["fetch_id"] == "900201"
    assert before_close.json()["data"]["is_closing"] is False

    later_now = datetime(2026, 12, 19, 11, 41, 0, tzinfo=UTC)
    app.dependency_overrides[get_now_utc] = lambda: later_now
    after_close = odds_client.get("/api/v1/races/48201/odds")
    assert after_close.status_code == 200
    assert after_close.json()["data"]["fetch_id"] == "900250"
    assert after_close.json()["data"]["is_closing"] is True
    assert after_close.json()["data"]["trifectas"] == [{"combination": [1, 3, 2], "odds": 10.0}]


def test_missing_race_odds_return_not_found(odds_client: TestClient, db_session: Session) -> None:
    _seed_race(db_session)
    db_session.commit()
    response = odds_client.get("/api/v1/races/99999/odds", headers={"X-Request-ID": "req_odds_404"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "レース 99999 は見つかりません。",
            "request_id": "req_odds_404",
        }
    }


def test_null_trifecta_odds_stay_null(odds_client: TestClient, db_session: Session) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=900201, available_at_utc=datetime(2026, 12, 19, 11, 35, 15, tzinfo=UTC))
    insert_odds_snapshot(
        db_session,
        race_id=48201,
        fetch_id=900201,
        source_updated_at_utc=datetime(2026, 12, 19, 11, 35, tzinfo=UTC),
    )
    insert_trifecta_odds(
        db_session,
        race_id=48201,
        fetch_id=900201,
        first_entry=1,
        second_entry=3,
        third_entry=2,
        odds=None,
    )
    db_session.commit()

    response = odds_client.get("/api/v1/races/48201/odds")
    assert response.status_code == 200
    assert response.json()["data"]["trifectas"] == [{"combination": [1, 3, 2], "odds": None}]
