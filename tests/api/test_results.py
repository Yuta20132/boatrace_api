from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app
from boatrace_api.schemas.result import ResultResponse
from tests.conftest import (
    insert_entry,
    insert_entry_result,
    insert_fetch,
    insert_payout,
    insert_race,
    insert_race_result,
)

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 50, 0, tzinfo=UTC)
FINISH = [
    (1, 1, 0.12, 1),
    (3, 2, 0.14, 3),
    (2, 3, 0.16, 2),
    (4, 4, 0.18, 4),
    (5, 5, 0.19, 5),
    (6, 6, 0.21, 6),
]


@pytest.fixture
def result_client(db_session: Session) -> Generator[TestClient, None, None]:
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


def _insert_confirmed_version(session: Session, fetch_id: int, payout_yen: int) -> None:
    insert_race_result(
        session,
        race_id=48201,
        fetch_id=fetch_id,
        technique_label="逃げ",
        refund_entries="[]",
        result_status="finished",
    )
    for entry_number, finish_order, start_timing, course in FINISH:
        insert_entry_result(
            session,
            race_id=48201,
            entry_number=entry_number,
            fetch_id=fetch_id,
            actual_course=course,
            actual_st=start_timing,
            race_time_sec=109.8 if entry_number == 1 else None,
            place_code=finish_order,
        )
    insert_payout(
        session,
        race_id=48201,
        fetch_id=fetch_id,
        bet_type="trifecta",
        item_index=0,
        combination="1-3-2",
        amount_yen=payout_yen,
        popularity=3,
    )


def test_confirmed_result_uses_same_published_version(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800100, available_at_utc=datetime(2026, 12, 19, 11, 45, tzinfo=UTC))
    _insert_confirmed_version(db_session, fetch_id=800100, payout_yen=900)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=datetime(2026, 12, 19, 11, 48, tzinfo=UTC))
    _insert_confirmed_version(db_session, fetch_id=800200, payout_yen=1140)
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    body = response.json()
    ResultResponse.model_validate(body)
    assert body["data"]["status"] == "confirmed"
    assert body["data"]["entries"][0]["race_time_sec"] == 109.8
    assert body["data"]["winning_technique"] == "逃げ"
    assert body["data"]["confirmed_at_utc"] == "2026-12-19T11:48:00Z"
    assert body["data"]["payouts"] == [
        {"bet_type": "trifecta", "combination": "1-3-2", "payout_yen": 1140, "popularity": 3}
    ]
    assert [entry["entry_number"] for entry in body["data"]["entries"]] == [1, 2, 3, 4, 5, 6]
    assert body["meta"] == {"checked_at_utc": "2026-12-19T11:50:00Z"}


def test_pending_before_result_is_confirmed(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    assert response.json()["data"] == {
        "race_id": "48201",
        "status": "pending",
        "winning_technique": None,
        "confirmed_at_utc": None,
        "entries": [],
        "payouts": [],
        "refund_entries": [],
    }


def test_unpublished_result_stays_pending(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=None)
    _insert_confirmed_version(db_session, fetch_id=800200, payout_yen=1140)
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "pending"
    assert response.json()["data"]["payouts"] == []


def test_entry_results_and_payouts_are_not_mixed_across_versions(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800100, available_at_utc=datetime(2026, 12, 19, 11, 45, tzinfo=UTC))
    _insert_confirmed_version(db_session, fetch_id=800100, payout_yen=900)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=datetime(2026, 12, 19, 11, 48, tzinfo=UTC))
    insert_race_result(
        db_session,
        race_id=48201,
        fetch_id=800200,
        technique_label="まくり",
        refund_entries="[]",
        result_status="finished",
    )
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["winning_technique"] == "まくり"
    assert body["entries"] == []
    assert body["payouts"] == []


def test_dead_heat_keeps_all_payout_rows(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=datetime(2026, 12, 19, 11, 48, tzinfo=UTC))
    insert_race_result(
        db_session,
        race_id=48201,
        fetch_id=800200,
        technique_label="逃げ",
        refund_entries="[]",
        result_status="finished",
    )
    for entry_number, finish_order, start_timing, course in (
        (1, 1, 0.12, 1),
        (2, 1, 0.13, 2),
        (3, 3, 0.16, 3),
        (4, 4, 0.18, 4),
        (5, 5, 0.19, 5),
        (6, 6, 0.21, 6),
    ):
        insert_entry_result(
            db_session,
            race_id=48201,
            entry_number=entry_number,
            fetch_id=800200,
            actual_course=course,
            actual_st=start_timing,
            place_code=finish_order,
        )
    insert_payout(
        db_session,
        race_id=48201,
        fetch_id=800200,
        bet_type="trifecta",
        item_index=0,
        combination="1-3-2",
        amount_yen=1140,
        popularity=3,
    )
    insert_payout(
        db_session,
        race_id=48201,
        fetch_id=800200,
        bet_type="trifecta",
        item_index=1,
        combination="2-3-1",
        amount_yen=2280,
        popularity=8,
    )
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    assert response.json()["data"]["payouts"] == [
        {"bet_type": "trifecta", "combination": "1-3-2", "payout_yen": 1140, "popularity": 3},
        {"bet_type": "trifecta", "combination": "2-3-1", "payout_yen": 2280, "popularity": 8},
    ]


def test_refund_and_withdrawn_entry_are_kept(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=datetime(2026, 12, 19, 11, 48, tzinfo=UTC))
    insert_race_result(
        db_session,
        race_id=48201,
        fetch_id=800200,
        technique_label="逃げ",
        refund_entries="[6]",
        result_status="finished",
    )
    for entry_number, finish_order, start_timing, course in FINISH[:5]:
        insert_entry_result(
            db_session,
            race_id=48201,
            entry_number=entry_number,
            fetch_id=800200,
            actual_course=course,
            actual_st=start_timing,
            place_code=finish_order,
        )
    insert_entry_result(
        db_session,
        race_id=48201,
        entry_number=6,
        fetch_id=800200,
        actual_course=None,
        actual_st=None,
        place_code=8,
        place_label="欠場",
    )
    insert_payout(
        db_session,
        race_id=48201,
        fetch_id=800200,
        bet_type="trifecta",
        item_index=0,
        combination="1-3-2",
        amount_yen=1140,
        popularity=3,
    )
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["refund_entries"] == [6]
    assert body["entries"][-1] == {
        "entry_number": 6,
        "finish_order": None,
        "start_timing": None,
        "course": None,
        "race_time_sec": None,
        "status_code": "欠場",
    }


def test_cancelled_result_uses_published_version(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    insert_fetch(db_session, fetch_id=800200, available_at_utc=datetime(2026, 12, 19, 11, 48, tzinfo=UTC))
    insert_race_result(
        db_session,
        race_id=48201,
        fetch_id=800200,
        technique_label=None,
        refund_entries="[1,2,3,4,5,6]",
        result_status="cancelled",
    )
    db_session.commit()

    response = result_client.get("/api/v1/races/48201/result")
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["status"] == "cancelled"
    assert body["refund_entries"] == [1, 2, 3, 4, 5, 6]
    assert body["winning_technique"] is None


def test_missing_race_result_returns_not_found(
    result_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    db_session.commit()
    response = result_client.get(
        "/api/v1/races/99999/result", headers={"X-Request-ID": "req_result_404"}
    )
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "レース 99999 は見つかりません。",
            "request_id": "req_result_404",
        }
    }
