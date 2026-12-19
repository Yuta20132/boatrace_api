from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from boatrace_api.services.races import list_races_for_date
from tests.conftest import insert_fetch, insert_program, insert_race


def test_prediction_status_is_pending_without_prediction_tables(db_session: Session) -> None:
    insert_fetch(db_session, fetch_id=1, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_race(db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=1,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    db_session.commit()

    races = list_races_for_date(
        db_session,
        race_date=date(2026, 12, 19),
        stadium_number=24,
        as_of=datetime(2026, 12, 19, 11, 36, tzinfo=UTC),
    )
    assert len(races) == 1
    assert races[0].race_id == "48201"
    assert races[0].prediction_status == "pending"
    assert races[0].race_status == "open"
