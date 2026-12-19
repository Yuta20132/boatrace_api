from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from boatrace_api.repositories.races import list_published_races
from tests.conftest import insert_fetch, insert_program, insert_race

AS_OF = datetime(2026, 12, 19, 11, 36, tzinfo=UTC)
RACE_DATE = date(2026, 12, 19)


def _seed_published_omura_and_suminoe(session: Session) -> None:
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


def test_non_race_day_returns_empty(db_session: Session) -> None:
    _seed_published_omura_and_suminoe(db_session)
    rows = list_published_races(
        db_session,
        race_date=date(2026, 12, 18),
        stadium_number=None,
        as_of_utc=AS_OF.replace(tzinfo=None),
    )
    assert rows == []


def test_stadium_filter_keeps_only_requested_stadium(db_session: Session) -> None:
    _seed_published_omura_and_suminoe(db_session)
    rows = list_published_races(
        db_session,
        race_date=RACE_DATE,
        stadium_number=24,
        as_of_utc=AS_OF.replace(tzinfo=None),
    )
    assert [row["race_id"] for row in rows] == [48201]
    assert rows[0]["stadium_number"] == 24
    assert rows[0]["closed_at_utc"] == datetime(2026, 12, 19, 11, 40)


def test_unpublished_and_future_programs_are_excluded(db_session: Session) -> None:
    insert_race(session=db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_fetch(db_session, fetch_id=10, available_at_utc=datetime(2026, 12, 19, 2, 0, tzinfo=UTC))
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=10,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    # Later unpublished rewrite must not change the deadline.
    insert_fetch(db_session, fetch_id=11, available_at_utc=None)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=11,
        closed_at_utc=datetime(2026, 12, 19, 12, 10, tzinfo=UTC),
    )
    # Published after as_of must not be visible yet.
    insert_fetch(db_session, fetch_id=12, available_at_utc=datetime(2026, 12, 19, 11, 50, tzinfo=UTC))
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=12,
        closed_at_utc=datetime(2026, 12, 19, 12, 30, tzinfo=UTC),
    )
    db_session.commit()

    rows = list_published_races(
        db_session,
        race_date=RACE_DATE,
        stadium_number=24,
        as_of_utc=AS_OF.replace(tzinfo=None),
    )
    assert len(rows) == 1
    assert rows[0]["closed_at_utc"] == datetime(2026, 12, 19, 11, 40)


def test_race_with_only_unpublished_program_is_omitted(db_session: Session) -> None:
    insert_race(session=db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_fetch(db_session, fetch_id=20, available_at_utc=None)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=20,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    db_session.commit()

    rows = list_published_races(
        db_session,
        race_date=RACE_DATE,
        stadium_number=None,
        as_of_utc=AS_OF.replace(tzinfo=None),
    )
    assert rows == []


def test_latest_published_program_wins_by_available_at_then_fetch_id(db_session: Session) -> None:
    insert_race(session=db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    published_at = datetime(2026, 12, 19, 2, 0, tzinfo=UTC)
    insert_fetch(db_session, fetch_id=30, available_at_utc=published_at)
    insert_fetch(db_session, fetch_id=31, available_at_utc=published_at)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=30,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=31,
        closed_at_utc=datetime(2026, 12, 19, 11, 45, tzinfo=UTC),
    )
    db_session.commit()

    rows = list_published_races(
        db_session,
        race_date=RACE_DATE,
        stadium_number=24,
        as_of_utc=AS_OF.replace(tzinfo=None),
    )
    assert len(rows) == 1
    assert rows[0]["closed_at_utc"] == datetime(2026, 12, 19, 11, 45)


def test_japan_race_date_is_independent_of_utc_calendar_date(db_session: Session) -> None:
    # 2026-12-18 23:30 UTC is 2026-12-19 08:30 JST.
    as_of = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    insert_fetch(db_session, fetch_id=40, available_at_utc=datetime(2026, 12, 18, 22, 0, tzinfo=UTC))
    insert_race(session=db_session, race_id=48201, race_date="2026-12-19", stadium_number=24, race_number=12)
    insert_program(
        db_session,
        race_id=48201,
        fetch_id=40,
        closed_at_utc=datetime(2026, 12, 19, 11, 40, tzinfo=UTC),
    )
    db_session.commit()

    rows = list_published_races(
        db_session,
        race_date=RACE_DATE,
        stadium_number=24,
        as_of_utc=as_of.replace(tzinfo=None),
    )
    assert len(rows) == 1
    assert rows[0]["race_date"] == date(2026, 12, 19)
