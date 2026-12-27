from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app
from boatrace_api.schemas.race import RaceDetailResponse
from tests.conftest import (
    insert_conditions,
    insert_entry,
    insert_entry_program,
    insert_fetch,
    insert_preview,
    insert_program,
    insert_race,
    insert_race_result,
    insert_weather,
)

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 36, 0, tzinfo=UTC)
RACERS = [
    (1, 4320, "大村 太郎", 0.14, 6.72, 0.11, 1),
    (2, 4418, "長崎 次郎", 0.16, 6.78, 0.15, 2),
    (3, 4503, "佐世保 三郎", 0.15, 6.75, 0.13, 3),
    (4, 4612, "諫早 四郎", 0.17, 6.81, 0.18, 4),
    (5, 4725, "島原 五郎", 0.18, 6.84, 0.19, 5),
    (6, 4831, "平戸 六郎", 0.19, None, None, None),
]


@pytest.fixture
def detail_client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _seed_published_race(session: Session, *, include_unpublished: bool = False) -> None:
    insert_fetch(session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_race(session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_program(
        session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
        title="優勝戦",
        distance_m=1800,
    )
    for entry_number, racer_number, racer_name, average_st, time_sec, st, course in RACERS:
        insert_entry(session, race_id=48201, entry_number=entry_number)
        insert_entry_program(
            session,
            race_id=48201,
            entry_number=entry_number,
            fetch_id=1,
            racer_number=racer_number,
            racer_name=racer_name,
            average_st=average_st,
        )
        if time_sec is not None:
            insert_preview(
                session,
                race_id=48201,
                entry_number=entry_number,
                fetch_id=1,
                exhibition_time_sec=time_sec,
                exhibition_st=st,
                exhibition_course=course,
            )
    insert_weather(
        session,
        race_id=48201,
        fetch_id=1,
        phase="preview",
        wind_speed_mps=2,
        wave_height_cm=2,
        water_temperature_c=14.5,
    )
    insert_weather(
        session,
        race_id=48201,
        fetch_id=1,
        phase="result",
        wind_speed_mps=9,
        wave_height_cm=8,
        water_temperature_c=20.0,
    )
    insert_conditions(session, race_id=48201, fetch_id=1)
    if include_unpublished:
        insert_fetch(session, fetch_id=2, available_at_utc=None)
        insert_program(
            session,
            race_id=48201,
            fetch_id=2,
            closed_at_utc=datetime(2026, 12, 19, 12, 10, tzinfo=UTC),
            title="未公開の締切変更",
            distance_m=1200,
        )
        insert_entry_program(
            session,
            race_id=48201,
            entry_number=1,
            fetch_id=2,
            racer_number=9999,
            racer_name="未公開 選手",
            average_st=0.30,
        )
        insert_preview(
            session,
            race_id=48201,
            entry_number=1,
            fetch_id=2,
            exhibition_time_sec=7.11,
            exhibition_st=0.29,
            exhibition_course=6,
        )
        insert_weather(
            session,
            race_id=48201,
            fetch_id=2,
            phase="preview",
            wind_speed_mps=12,
            wave_height_cm=10,
            water_temperature_c=18.0,
        )
        insert_conditions(
            session,
            race_id=48201,
            fetch_id=2,
            is_cancelled=True,
            withdrawn_entries="[1]",
        )
    session.commit()


def test_published_race_detail(detail_client: TestClient, db_session: Session) -> None:
    _seed_published_race(db_session)
    response = detail_client.get("/api/v1/races/48201")
    assert response.status_code == 200
    body = response.json()
    parsed = RaceDetailResponse.model_validate(body)
    assert parsed.data.prediction is None
    assert parsed.data.analysis is None
    race = body["data"]["race"]
    assert race["race_id"] == "48201"
    assert race["closed_at_utc"] == "2026-12-19T11:40:00Z"
    assert race["title"] == "優勝戦"
    assert race["distance_m"] == 1800
    assert race["race_status"] == "open"
    assert race["prediction_status"] == "pending"
    entries = body["data"]["entries"]
    assert [entry["entry_number"] for entry in entries] == [1, 2, 3, 4, 5, 6]
    assert entries[0]["racer_number"] == "4320"
    assert entries[0]["exhibition_time_sec"] == 6.72
    assert entries[5]["exhibition_time_sec"] is None
    assert entries[5]["exhibition_st"] is None
    assert entries[5]["exhibition_course"] is None
    assert body["data"]["weather"] == {
        "relative_wind_direction": None, "air_temperature_c": None, "weather_label": None,
        "wind_speed_mps": 2.0,
        "wave_height_cm": 2.0,
        "water_temperature_c": 14.5,
    }
    assert body["data"]["conditions"]["is_cancelled"] is False
    assert body["meta"] == {"as_of": "2026-12-19T11:36:00Z"}


def test_missing_race_returns_not_found(detail_client: TestClient, db_session: Session) -> None:
    _seed_published_race(db_session)
    response = detail_client.get("/api/v1/races/99999", headers={"X-Request-ID": "req_404"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "レース 99999 は見つかりません。",
            "request_id": "req_404",
        }
    }


def test_unpublished_rows_are_excluded_from_detail(
    detail_client: TestClient, db_session: Session
) -> None:
    _seed_published_race(db_session, include_unpublished=True)
    db_session.execute(text(
        "UPDATE entry_programs SET rank_label='A1', national_top_2_percent=43.25, "
        "motor_number=17, weight_kg=52.5 WHERE race_id=48201 AND entry_number=1 AND fetch_id=1"
    ))
    db_session.execute(text(
        "UPDATE entry_previews SET weight_kg=52, tilt_deg=-0.5, parts_changed_count=0 "
        "WHERE race_id=48201 AND entry_number=1 AND fetch_id=1"
    ))
    db_session.commit()
    response = detail_client.get("/api/v1/races/48201")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["race"]["closed_at_utc"] == "2026-12-19T11:40:00Z"
    assert data["race"]["title"] == "優勝戦"
    assert data["entries"][0]["racer_number"] == "4320"
    entry = data["entries"][0]
    assert entry["rank_label"] == "A1"
    assert entry["national_top_2_percent"] == 43.25
    assert entry["motor_number"] == 17
    assert entry["weight_kg"] == 52.5
    assert entry["exhibition_weight_kg"] == 52
    assert entry["tilt_deg"] == -0.5
    assert entry["parts_changed_count"] == 0
    assert data["entries"][0]["exhibition_time_sec"] == 6.72
    assert data["weather"]["wind_speed_mps"] == 2.0
    assert data["conditions"]["is_cancelled"] is False
    assert data["prediction"] is None
    assert data["analysis"] is None


def test_prediction_and_analysis_are_null(
    detail_client: TestClient, db_session: Session
) -> None:
    _seed_published_race(db_session)
    response = detail_client.get("/api/v1/races/48201")
    assert response.status_code == 200
    assert response.json()["data"]["prediction"] is None
    assert response.json()["data"]["analysis"] is None


def test_published_result_marks_detail_finished(
    detail_client: TestClient, db_session: Session
) -> None:
    _seed_published_race(db_session)
    insert_fetch(
        db_session, fetch_id=3, available_at_utc=datetime(2026, 12, 19, 11, 30, tzinfo=UTC)
    )
    insert_race_result(
        db_session, race_id=48201, fetch_id=3, technique_label="逃げ", result_status="finished"
    )
    db_session.commit()

    current = detail_client.get("/api/v1/races/48201")
    historical = detail_client.get(
        "/api/v1/races/48201", params={"as_of": "2026-12-19T11:20:00Z"}
    )
    assert current.json()["data"]["race"]["race_status"] == "finished"
    assert historical.json()["data"]["race"]["race_status"] == "open"


def test_racer_uses_latest_published_entries(detail_client: TestClient, db_session: Session) -> None:
    _seed_published_race(db_session)
    for fetch_id, number, published in [(91, 4320, FIXED_NOW_UTC), (92, 4999, None)]:
        insert_fetch(db_session, fetch_id=fetch_id, available_at_utc=published)
        insert_entry_program(
            db_session, race_id=48201, entry_number=1, fetch_id=fetch_id,
            racer_number=number, racer_name="更新後", average_st=None,
        )
    db_session.commit()
    assert detail_client.get("/api/v1/racers/4999").status_code == 404
    assert detail_client.get("/api/v1/racers/4320").json()["data"] == {
        "racer_number": "4320",
        "racer_name": "更新後",
        "races": [{
            "race_id": "48201", "race_date": "2026-12-19", "stadium_number": 24,
            "stadium_name": "大村", "race_number": 12,
        }],
    }
    insert_fetch(db_session, fetch_id=93, available_at_utc=FIXED_NOW_UTC)
    insert_entry_program(
        db_session, race_id=48201, entry_number=1, fetch_id=93,
        racer_number=4999, racer_name="交代", average_st=None,
    )
    db_session.commit()
    assert detail_client.get("/api/v1/racers/4320").status_code == 404


def test_venue_data_uses_available_versions_and_meeting_ranks(
    detail_client: TestClient, db_session: Session,
) -> None:
    _seed_published_race(db_session, include_unpublished=True)
    for statement in (
        "UPDATE races SET meeting_id=8 WHERE id=48201",
        "INSERT INTO pre_inspections (meeting_id,racer_number,fetch_id,time_sec) VALUES "
        "(8,4320,1,6.7),(8,4320,2,6.1),(8,5001,1,6.6),(8,5002,1,6.7),(9,5003,1,6.3)",
        "INSERT INTO meeting_standings (meeting_id,racer_number,fetch_id,ranking,score_rate,"
        "penalty_points) VALUES (8,4320,1,5,7.25,0),(8,4320,2,1,10,0)",
        "INSERT INTO original_exhibitions (race_id,entry_number,fetch_id,turn_time_sec) VALUES "
        "(48201,1,1,5.33),(48201,1,2,4.99)",
        "INSERT INTO entry_motor_ratings (race_id,entry_number,fetch_id,turn_rating) VALUES "
        "(48201,1,1,'◎')",
        "INSERT INTO racer_comments (fetch_id,item_index,stadium_number,racer_number,race_id,"
        "published_at_utc,comment_type,body) VALUES "
        "(1,1,24,4320,48201,NULL,'before_race','伸び良好'),"
        "(1,2,24,4320,48201,'2026-12-19 12:00:00','after_race','結果'),"
        "(2,1,24,4320,48201,NULL,'unknown','未公開')",
    ):
        db_session.execute(text(statement))
    db_session.commit()
    data = detail_client.get("/api/v1/races/48201").json()["data"]["entries"]
    row = data[0]
    assert row["inspection_rank"] == 2 and row["inspection_count"] == 3
    assert row["standings"][0]["score_rate"] == 7.25
    assert row["turn_time_sec"] == 5.33 and row["turn_rating"] == "◎"
    assert row["racer_comment"] == "伸び良好"
    assert data[1]["inspection_rank"] is None and data[1]["racer_comment"] is None


def test_tides_respect_japan_date_and_observation_cutoff(detail_client, db_session):
    _seed_published_race(db_session, include_unpublished=True)
    db_session.execute(text("""
        INSERT INTO tide_observations VALUES
        (24,1,'A','predicted','2026-12-18 14:00:00',1,'DL'),
        (24,1,'A','predicted','2026-12-19 12:00:00',2,'DL'),
        (24,1,'A','observed','2026-12-19 12:00:00',3,'DL'),
        (24,2,'A','observed','2026-12-19 09:00:00',4,'DL'),
        (24,1,'A','observed','2026-12-18 15:00:00',0,'DL')
    """))
    db_session.commit()
    data = detail_client.get("/api/v1/races/48201").json()["data"]
    assert sorted(t["height_cm"] for t in data["tides"]) == [0, 2]


def test_latest_complete_preview_wins_without_mixing_versions(detail_client, db_session):
    _seed_published_race(db_session)
    for fid, hour in [(2, 10), (3, 11), (4, 12)]:
        insert_fetch(db_session, fetch_id=fid, available_at_utc=datetime(2026,12,19,hour,tzinfo=UTC))
    for lane, fid, course, seconds, st in [
        (1, 2, None, None, None), (1, 3, None, 6.4, None), (1, 4, 1, 6.3, 0.04),
        (2, 2, 2, 6.66, 0), (3, 3, 3, 6.77, -0.01), (6, 3, None, 6.9, None),
    ]:
        insert_preview(db_session, race_id=48201, entry_number=lane, fetch_id=fid,
                       exhibition_course=course, exhibition_time_sec=seconds, exhibition_st=st)
    db_session.commit()
    entries = detail_client.get("/api/v1/races/48201").json()["data"]["entries"]
    assert entries[0]["exhibition_time_sec"] == 6.72
    assert entries[0]["exhibition_course"] == 1
    assert entries[1]["exhibition_st"] == 0
    assert entries[2]["exhibition_st"] == -0.01
    assert entries[5]["exhibition_time_sec"] == 6.9 and entries[5]["exhibition_course"] is None
