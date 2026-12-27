from collections.abc import Generator
from datetime import UTC, datetime
from itertools import permutations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from boatrace_api.config import get_settings
from boatrace_api.dependencies import get_db, get_now_utc, require_auth
from boatrace_api.main import app
from boatrace_api.schemas.analysis import AnalysisResponse
from boatrace_api.schemas.prediction import PredictionDetailResponse, PredictionSummaryResponse
from tests.conftest import insert_conditions, insert_fetch, insert_program, insert_race

FIXED_NOW_UTC = datetime(2026, 12, 19, 11, 36, 0, tzinfo=UTC)

PREDICTION_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS `prediction_sets` (
  `prediction_id` VARCHAR(64) NOT NULL,
  `race_id` BIGINT UNSIGNED NOT NULL,
  `run_id` VARCHAR(64) NOT NULL,
  `prediction_at_utc` DATETIME(6) NOT NULL,
  `closed_at_utc` DATETIME(6) NOT NULL,
  `input_hash` CHAR(64) NOT NULL,
  `mode` VARCHAR(16) NOT NULL,
  `published_at_utc` DATETIME(6) NULL,
  PRIMARY KEY (`prediction_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `trifecta_predictions` (
  `prediction_id` VARCHAR(64) NOT NULL,
  `first_entry` TINYINT UNSIGNED NOT NULL,
  `second_entry` TINYINT UNSIGNED NOT NULL,
  `third_entry` TINYINT UNSIGNED NOT NULL,
  `probability` DECIMAL(12,10) NOT NULL,
  PRIMARY KEY (`prediction_id`, `first_entry`, `second_entry`, `third_entry`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `prediction_evidence` (
  `prediction_id` VARCHAR(64) NOT NULL,
  `evidence_id` VARCHAR(64) NOT NULL,
  `metric` VARCHAR(64) NOT NULL,
  `entry_number` TINYINT UNSIGNED NULL,
  `value` DECIMAL(12,4) NULL,
  `unit` VARCHAR(16) NULL,
  `source_table` VARCHAR(64) NOT NULL,
  `fetch_id` BIGINT UNSIGNED NOT NULL,
  `available_at_utc` DATETIME(6) NOT NULL,
  PRIMARY KEY (`prediction_id`, `evidence_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `race_analyses` (
  `analysis_id` VARCHAR(64) NOT NULL,
  `prediction_id` VARCHAR(64) NOT NULL,
  `version_key` VARCHAR(64) NOT NULL,
  `status` VARCHAR(16) NOT NULL,
  `payload` JSON NULL,
  `published_at_utc` DATETIME(6) NULL,
  PRIMARY KEY (`analysis_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


@pytest.fixture
def prediction_client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_now_utc] = lambda: FIXED_NOW_UTC
    app.dependency_overrides[require_auth] = lambda: None
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _seed_race(session: Session, *, cancelled: bool = False) -> None:
    insert_fetch(session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_race(session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_program(
        session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    insert_conditions(session, race_id=48201, fetch_id=1, is_cancelled=cancelled)
    session.commit()


def _create_prediction_tables(session: Session) -> None:
    for statement in PREDICTION_TABLES_SQL.split(";"):
        sql = statement.strip()
        if sql:
            session.execute(text(sql))
    session.commit()


def _drop_prediction_tables(session: Session) -> None:
    session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
    for table in (
        "race_analyses",
        "prediction_evidence",
        "trifecta_predictions",
        "prediction_sets",
    ):
        session.execute(text(f"DROP TABLE IF EXISTS `{table}`"))
    session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    session.commit()


def _insert_complete_prediction(
    session: Session,
    *,
    prediction_id: str = "pred_001",
    run_id: str = "v001_baseline_20261219_010000",
    prediction_at_utc: str = "2026-12-19 11:35:00",
    published_at_utc: str = "2026-12-19 11:35:04",
) -> None:
    session.execute(
        text(
            """
            INSERT INTO prediction_sets (
                prediction_id, race_id, run_id, prediction_at_utc, closed_at_utc,
                input_hash, mode, published_at_utc
            ) VALUES (
                :prediction_id, 48201, :run_id, :prediction_at_utc, '2026-12-19 11:40:00',
                :input_hash, 'live', :published_at_utc
            )
            """
        ),
        {
            "prediction_id": prediction_id,
            "run_id": run_id,
            "prediction_at_utc": prediction_at_utc,
            "published_at_utc": published_at_utc,
            "input_hash": "a" * 64,
        },
    )
    combinations = list(permutations(range(1, 7), 3))
    remaining = 1.0
    for index, (first, second, third) in enumerate(combinations):
        if index == 0:
            probability = 0.084
        elif index == len(combinations) - 1:
            probability = remaining
        else:
            probability = (1.0 - 0.084) / (len(combinations) - 1)
        remaining -= probability
        session.execute(
            text(
                """
                INSERT INTO trifecta_predictions (
                    prediction_id, first_entry, second_entry, third_entry, probability
                ) VALUES (
                    :prediction_id, :first_entry, :second_entry, :third_entry, :probability
                )
                """
            ),
            {
                "prediction_id": prediction_id,
                "first_entry": first,
                "second_entry": second,
                "third_entry": third,
                "probability": probability,
            },
        )
    session.commit()


def test_existing_race_without_prediction_tables_is_pending(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    response = prediction_client.get("/api/v1/races/48201/predictions")
    assert response.status_code == 200
    body = response.json()
    PredictionSummaryResponse.model_validate(body)
    assert body["data"] == {
        "race_id": "48201",
        "prediction_id": None,
        "run_id": None,
        "prediction_at_utc": None,
        "published_at_utc": None,
        "status": "pending",
    }


def test_cancelled_race_prediction_is_unavailable(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session, cancelled=True)
    summary = prediction_client.get("/api/v1/races/48201/predictions")
    listing = prediction_client.get("/api/v1/races?date=2026-12-19&stadium_number=24")
    detail = prediction_client.get("/api/v1/races/48201")
    assert summary.status_code == 200
    assert summary.json()["data"]["status"] == "unavailable"
    assert listing.json()["data"][0]["race_status"] == "cancelled"
    assert listing.json()["data"][0]["prediction_status"] == "unavailable"
    assert detail.json()["data"]["race"]["prediction_status"] == "unavailable"
    assert detail.json()["data"]["prediction"] is None
    assert detail.json()["data"]["analysis"] is None


def test_missing_prediction_id_returns_not_found(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    for url in (
        "/api/v1/predictions/pred_001",
        "/api/v1/predictions/pred_001/analysis",
        "/api/v1/predictions/pred_001/evidence",
    ):
        response = prediction_client.get(url, headers={"X-Request-ID": "req_pred_404"})
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
        assert response.json()["error"]["message"] == "予測 pred_001 は見つかりません。"


def test_missing_race_prediction_summary_returns_not_found(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    response = prediction_client.get(
        "/api/v1/races/99999/predictions", headers={"X-Request-ID": "req_race_pred_404"}
    )
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "レース 99999 は見つかりません。"


def test_saved_prediction_rows_are_returned_without_invention(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    try:
        _insert_complete_prediction(db_session)
        db_session.execute(
            text(
                """
                INSERT INTO prediction_evidence (
                    prediction_id, evidence_id, metric, entry_number, value, unit,
                    source_table, fetch_id, available_at_utc
                ) VALUES (
                    'pred_001', 'e1', 'exhibition_time_sec', 1, 6.72, 'sec',
                    'entry_previews', 1, '2026-12-19 11:25:00'
                )
                """
            )
        )
        db_session.commit()

        summary = prediction_client.get("/api/v1/races/48201/predictions")
        assert summary.status_code == 200
        assert summary.json()["data"]["status"] == "ready"
        assert summary.json()["data"]["prediction_id"] == "pred_001"

        detail = prediction_client.get("/api/v1/predictions/pred_001?limit=1")
        assert detail.status_code == 200
        PredictionDetailResponse.model_validate(detail.json())
        assert detail.json()["data"]["trifectas"][0]["probability"] == 0.084
        assert detail.json()["meta"]["total"] == 120
        assert detail.json()["meta"]["limit"] == 1

        analysis = prediction_client.get("/api/v1/predictions/pred_001/analysis")
        assert analysis.status_code == 200
        AnalysisResponse.model_validate(analysis.json())
        assert analysis.json()["data"]["status"] == "pending"
        assert analysis.json()["data"]["payload"] is None
        assert analysis.json()["meta"]["retry_after_seconds"] == 5

        evidence = prediction_client.get("/api/v1/predictions/pred_001/evidence")
        assert evidence.status_code == 200
        assert evidence.json()["data"]["items"][0]["evidence_id"] == "e1"
        assert evidence.json()["data"]["items"][0]["value"] == 6.72

        race_detail = prediction_client.get("/api/v1/races/48201")
        assert race_detail.json()["data"]["race"]["prediction_status"] == "ready"
        assert race_detail.json()["data"]["prediction"]["prediction_id"] == "pred_001"
        assert race_detail.json()["data"]["analysis"]["status"] == "pending"
        assert len(race_detail.json()["data"]["prediction"]["top_trifectas"]) == 5
    finally:
        _drop_prediction_tables(db_session)


def test_dropped_prediction_tables_stay_pending_or_not_found(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    _drop_prediction_tables(db_session)

    summary = prediction_client.get("/api/v1/races/48201/predictions")
    assert summary.status_code == 200
    assert summary.json()["data"]["status"] == "pending"
    missing = prediction_client.get("/api/v1/predictions/pred_001")
    assert missing.status_code == 404


def test_withdrawn_race_without_prediction_is_unavailable(
    prediction_client: TestClient, db_session: Session
) -> None:
    insert_fetch(db_session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_race(db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    insert_conditions(db_session, race_id=48201, fetch_id=1, withdrawn_entries="[2]")
    db_session.commit()

    summary = prediction_client.get("/api/v1/races/48201/predictions")
    detail = prediction_client.get("/api/v1/races/48201")
    assert summary.status_code == 200
    assert summary.json()["data"]["status"] == "unavailable"
    assert detail.json()["data"]["race"]["prediction_status"] == "unavailable"
    assert detail.json()["data"]["prediction"] is None
    assert detail.json()["data"]["analysis"] is None


def test_deadline_change_hides_saved_prediction(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    try:
        _insert_complete_prediction(db_session)
        insert_fetch(
            db_session, fetch_id=2, available_at_utc=datetime(2026, 12, 19, 11, 36, tzinfo=UTC)
        )
        insert_program(
            db_session,
            race_id=48201,
            fetch_id=2,
            closed_at_utc=datetime(2026, 12, 19, 11, 50, tzinfo=UTC),
        )
        db_session.commit()

        summary = prediction_client.get("/api/v1/races/48201/predictions")
        stale = prediction_client.get("/api/v1/predictions/pred_001")
        detail = prediction_client.get("/api/v1/races/48201")
        assert summary.status_code == 200
        assert summary.json()["data"]["status"] == "unavailable"
        assert summary.json()["data"]["prediction_id"] is None
        assert stale.status_code == 404
        assert detail.json()["data"]["race"]["prediction_status"] == "unavailable"
        assert detail.json()["data"]["prediction"] is None
    finally:
        _drop_prediction_tables(db_session)


def test_historical_as_of_does_not_poll_analysis(
    prediction_client: TestClient, db_session: Session
) -> None:
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    try:
        _insert_complete_prediction(db_session)
        response = prediction_client.get(
            "/api/v1/predictions/pred_001/analysis",
            params={"as_of": "2026-12-19T11:35:30Z"},
        )
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "pending"
        assert response.json()["meta"]["retry_after_seconds"] is None
    finally:
        _drop_prediction_tables(db_session)


def test_adopted_run_id_hides_other_live_predictions(
    prediction_client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    monkeypatch.setenv("ADOPTED_RUN_ID", "v001_baseline_20261219_010000")
    get_settings.cache_clear()
    try:
        _insert_complete_prediction(db_session)
        _insert_complete_prediction(
            db_session,
            prediction_id="pred_other",
            run_id="v002_other_20261219_020000",
            prediction_at_utc="2026-12-19 11:35:30",
            published_at_utc="2026-12-19 11:35:34",
        )

        summary = prediction_client.get("/api/v1/races/48201/predictions")
        adopted = prediction_client.get("/api/v1/predictions/pred_001")
        other = prediction_client.get("/api/v1/predictions/pred_other")
        detail = prediction_client.get("/api/v1/races/48201")
        assert summary.status_code == 200
        assert summary.json()["data"]["status"] == "ready"
        assert summary.json()["data"]["prediction_id"] == "pred_001"
        assert summary.json()["data"]["run_id"] == "v001_baseline_20261219_010000"
        assert adopted.status_code == 200
        assert other.status_code == 404
        assert detail.json()["data"]["prediction"]["prediction_id"] == "pred_001"
    finally:
        get_settings.cache_clear()
        _drop_prediction_tables(db_session)


def test_podium_totals_baseline_and_settled_hit_rate(prediction_client, db_session):
    _seed_race(db_session)
    _create_prediction_tables(db_session)
    try:
        _insert_complete_prediction(db_session)
        _insert_complete_prediction(db_session, prediction_id="early",
                                    prediction_at_utc="2026-12-19 01:30:00",
                                    published_at_utc="2026-12-19 01:31:00")
        _insert_complete_prediction(db_session, prediction_id="past")
        insert_race(db_session, race_id=48000, race_date="2026-12-18", stadium_number=24, race_number=1)
        for sql in (
            "UPDATE prediction_sets SET race_id=48000, prediction_at_utc='2026-12-18 01:00:00',"
            "published_at_utc='2026-12-18 01:01:00',closed_at_utc='2026-12-18 01:05:00' "
            "WHERE prediction_id='past'",
            "INSERT INTO race_entries VALUES (48201,1),(48000,1),(48000,2),(48000,3)",
            "INSERT INTO entry_previews (race_id,entry_number,fetch_id,exhibition_time_sec) "
            "VALUES (48201,1,1,6.8)",
            "INSERT INTO race_results (race_id,fetch_id,result_status) VALUES (48000,1,'finished')",
            "INSERT INTO entry_results (race_id,entry_number,fetch_id,place_code) VALUES "
            "(48000,1,1,1),(48000,2,1,2),(48000,3,1,3)",
        ):
            db_session.execute(text(sql))
        db_session.commit()
        data = prediction_client.get("/api/v1/predictions/pred_001?limit=1").json()["data"]
        for key in ("first", "second", "third"):
            assert sum(data[key + "_place_probabilities"]) == pytest.approx(1)
        assert data["before_exhibition_first"] == data["first_place_probabilities"]
        assert data["evaluated_races"] == data["top_five_hits"] == 1
        old = prediction_client.get("/api/v1/predictions/early").json()["data"]
        assert old["before_exhibition_first"] is None and old["evaluated_races"] == 0
    finally:
        _drop_prediction_tables(db_session)
