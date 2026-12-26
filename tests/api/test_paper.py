import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from boatrace_api.dependencies import get_now_utc
from boatrace_api.main import app
from tests.api.test_predictions import (
    _create_prediction_tables,
    _drop_prediction_tables,
    _insert_complete_prediction,
    _seed_race,
    prediction_client as prediction_client,
)

COMPARE = "/api/v1/races/48201/paper-predictions"
HISTORY = "/api/v1/paper/history?start_date=2026-12-19&end_date=2026-12-19"


@pytest.fixture
def paper(db_session, prediction_client):
    db = db_session
    _seed_race(db)
    _create_prediction_tables(db)
    try:
        db.execute(
            text("""CREATE TABLE paper_decisions(prediction_id VARCHAR(64) PRIMARY KEY,
            family VARCHAR(16),decision JSON,stakes_yen JSON)
            ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        )
        db.execute(
            text("""CREATE TABLE paper_settlements(prediction_id VARCHAR(64) PRIMARY KEY,
            settled_at_utc DATETIME(6),outcome VARCHAR(16),returned_per_bet_yen INT)
            ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        )
        for name in ("fixed", "quarterly", "archive"):
            _insert_complete_prediction(db, prediction_id=name, run_id=name)
            fixed = name == "fixed"
            actions = (
                {"4-B": "buy", "at_least_two": "buy"}
                if fixed
                else {"all_three": "outside_rule"}
            )
            decision = {
                "ticket": "1-2-3",
                "votes": 6,
                "band12": 4,
                "band10": 5,
                "a_class": 4,
                "gap": 3.2,
                "blocked": None,
                "matches": {"4-B": True, "4-C": True, "7-A": False},
                "decisions": actions,
            }
            db.execute(
                text("INSERT INTO paper_decisions VALUES (:pid,:family,:d,:s)"),
                {
                    "pid": name,
                    "family": "fixed" if fixed else "quarterly",
                    "d": json.dumps(decision),
                    "s": json.dumps({k: 100 for k, v in actions.items() if v == "buy"}),
                },
            )
        db.execute(
            text(
                "UPDATE prediction_sets SET mode='replay',published_at_utc=NULL WHERE prediction_id='archive'"
            )
        )
        db.execute(
            text(
                "INSERT INTO paper_settlements VALUES ('fixed','2026-12-19 11:50:00','hit',330)"
            )
        )
        for i, when in enumerate(["11:35:05", "11:35:20"]):
            db.execute(
                text("""INSERT INTO race_analyses VALUES
                 (:id,'fixed',:version,'ready',:payload,:at)"""),
                {
                    "id": str(i),
                    "version": str(i),
                    "payload": json.dumps({"summary": f"版{i}"}),
                    "at": "2026-12-19 " + when,
                },
            )
        db.commit()
        app.dependency_overrides[get_now_utc] = lambda: datetime(
            2026, 12, 19, 12, tzinfo=UTC
        )
        yield prediction_client
    finally:
        db.rollback()
        for table in ("paper_decisions", "paper_settlements"):
            db.execute(text(f"DROP TABLE IF EXISTS {table}"))
        _drop_prediction_tables(db)


def test_comparison_and_analysis_asof(paper):
    assert (
        paper.get(COMPARE, params={"as_of": "2026-12-19T11:35:03Z"}).json()["data"]
        == []
    )
    before = paper.get(COMPARE, params={"as_of": "2026-12-19T11:35:04Z"}).json()["data"]
    assert before[0]["analysis"]["status"] == "pending"
    rows = paper.get(
        COMPARE, params={"as_of": "2026-12-19T11:35:08Z", "limit": 2}
    ).json()["data"]
    assert [r["prediction"]["prediction_id"] for r in rows] == ["fixed", "quarterly"]
    assert len(rows[0]["prediction"]["trifectas"]) == 2
    assert rows[0]["analysis"]["payload"]["summary"] == "版0"
    assert (
        paper.get(COMPARE).json()["data"][0]["analysis"]["payload"]["summary"] == "版1"
    )
    assert paper.get("/api/v1/predictions/archive/analysis").status_code == 404


def test_history_asof_and_strategy(paper):
    before = paper.get(HISTORY + "&as_of=2026-12-19T11:45:00Z").json()
    assert len(before["data"]) == 3
    assert (
        before["totals"][0]["pending"] == 1 and before["totals"][0]["roi_pct"] is None
    )
    assert before["data"][0]["returned_yen"] is None
    after = paper.get(HISTORY).json()
    assert after["totals"][2]["skipped"] == 1 and after["totals"][2]["roi_pct"] is None
    for total in after["totals"][:2]:
        assert total["bets"] == 1 and total["hits"] == 1 and total["pending"] == 0
        assert total["net_yen"] == 230 and total["roi_pct"] == 330
    assert paper.get(HISTORY + "&strategy=4-B").json()["meta"]["count"] == 1
    assert paper.get(HISTORY + "&strategy=unknown").status_code == 400


def test_adopted_and_cancelled(paper, db_session, monkeypatch):
    from boatrace_api.config import get_settings

    monkeypatch.setattr(get_settings(), "adopted_run_id", "fixed")
    assert len(paper.get(COMPARE).json()["data"]) == 1
    assert len(paper.get(HISTORY).json()["data"]) == 2
    db_session.execute(text("UPDATE race_conditions SET is_cancelled=1"))
    db_session.commit()
    assert paper.get(COMPARE).json()["data"] == []
    assert len(paper.get(HISTORY).json()["data"]) == 2


def test_running_is_current_only(paper, db_session):
    db_session.execute(
        text("""INSERT INTO race_analyses VALUES
        ('q','quarterly','1','running',NULL,NULL)""")
    )
    db_session.commit()
    path = "/api/v1/predictions/quarterly/analysis"
    assert paper.get(path).json()["data"]["status"] == "running"
    assert paper.get(COMPARE).json()["data"][1]["analysis"]["status"] == "running"
    old = paper.get(path, params={"as_of": "2026-12-19T11:36:00Z"}).json()
    assert old["data"]["status"] == "pending"
    assert old["meta"]["retry_after_seconds"] is None


@pytest.mark.parametrize(("outcome", "amount"), [("miss", 0), ("refund", 100)])
def test_settlement(paper, db_session, outcome, amount):
    db_session.execute(
        text(
            "UPDATE paper_settlements SET outcome=:outcome,returned_per_bet_yen=:amount"
        ),
        {"outcome": outcome, "amount": amount},
    )
    db_session.commit()
    total = paper.get(HISTORY + "&strategy=4-B").json()["totals"][0]
    assert total["refunds"] == int(outcome == "refund")
    assert total["net_yen"] == amount - 100
    assert total["roi_pct"] == amount
