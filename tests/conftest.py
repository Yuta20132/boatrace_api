from collections.abc import Generator
from datetime import UTC, datetime
from os import getenv
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

SCHEMA_SQL_PATH = Path(__file__).resolve().parent / "fixtures" / "crawler_list_schema.sql"
SHARED_DB_NAMES = {"boatrace"}
SHARED_DB_HOSTS = {"shared-mysql"}


def _test_db_settings() -> dict[str, str] | None:
    name = getenv("TEST_DB_NAME")
    if not name:
        return None
    host = getenv("TEST_DB_HOST", "127.0.0.1")
    if name in SHARED_DB_NAMES or host in SHARED_DB_HOSTS:
        raise RuntimeError(
            "DB integration tests must use a dedicated schema, not the shared collector DB."
        )
    return {
        "host": host,
        "port": getenv("TEST_DB_PORT", "3306"),
        "name": name,
        "user": getenv("TEST_DB_USER", "boatrace_test"),
        "password": getenv("TEST_DB_PASSWORD", ""),
    }


def _database_url(settings: dict[str, str]) -> str:
    return (
        f"mysql+pymysql://{settings['user']}:{settings['password']}"
        f"@{settings['host']}:{settings['port']}/{settings['name']}?charset=utf8mb4"
    )


@pytest.fixture(scope="session")
def test_db_engine() -> Generator[Engine, None, None]:
    settings = _test_db_settings()
    if settings is None:
        pytest.skip("TEST_DB_NAME is not set; skipping dedicated-schema DB tests")

    engine = create_engine(
        _database_url(settings),
        pool_pre_ping=True,
        future=True,
    )
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except OperationalError as exc:
        engine.dispose()
        pytest.skip(f"Dedicated test DB is unavailable: {exc}")

    schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
    with engine.begin() as connection:
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in (
            "original_exhibitions",
            "entry_motor_ratings",
            "racer_comments",
            "pre_inspections",
            "meeting_standings",
            "payouts",
            "entry_results",
            "race_results",
            "trifecta_odds",
            "odds_snapshots",
            "entry_previews",
            "entry_programs",
            "tide_observations",
            "race_weather",
            "race_conditions",
            "race_entries",
            "race_programs",
            "races",
            "stadiums",
            "source_fetches",
        ):
            connection.execute(text(f"DROP TABLE IF EXISTS `{table}`"))
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        for statement in schema_sql.split(";"):
            sql = statement.strip()
            if sql:
                connection.execute(text(sql))
        connection.execute(
            text(
                """
                INSERT INTO stadiums (stadium_number, name) VALUES
                    (12, '住之江'),
                    (24, '大村')
                """
            )
        )

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_db_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(
        bind=test_db_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = factory()
    try:
        session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in (
            "original_exhibitions",
            "entry_motor_ratings",
            "racer_comments",
            "pre_inspections",
            "meeting_standings",
            "payouts",
            "entry_results",
            "race_results",
            "trifecta_odds",
            "odds_snapshots",
            "entry_previews",
            "entry_programs",
            "tide_observations",
            "race_weather",
            "race_conditions",
            "race_entries",
            "race_programs",
            "races",
            "source_fetches",
        ):
            session.execute(text(f"DELETE FROM `{table}`"))
        session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        session.commit()
        yield session
    finally:
        session.close()


def insert_fetch(
    session: Session,
    *,
    fetch_id: int,
    available_at_utc: datetime | None,
    fetched_at_utc: datetime | None = None,
) -> None:
    fetched = fetched_at_utc or available_at_utc or datetime(2026, 12, 19, 0, 0, tzinfo=UTC)
    session.execute(
        text(
            """
            INSERT INTO source_fetches (
                id, source_kind, source_url, fetched_at_utc, available_at_utc, raw_path, body_sha256
            ) VALUES (
                :id, 'open_api', :source_url, :fetched_at_utc, :available_at_utc, :raw_path, :body_sha256
            )
            """
        ),
        {
            "id": fetch_id,
            "source_url": f"https://example.test/fetch/{fetch_id}",
            "fetched_at_utc": _naive_utc(fetched),
            "available_at_utc": None if available_at_utc is None else _naive_utc(available_at_utc),
            "raw_path": f"raw/{fetch_id}.json.gz",
            "body_sha256": bytes.fromhex(f"{fetch_id:064x}"),
        },
    )


def insert_race(
    session: Session,
    *,
    race_id: int,
    race_date: str,
    stadium_number: int,
    race_number: int,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO races (id, race_date, stadium_number, race_number)
            VALUES (:id, :race_date, :stadium_number, :race_number)
            """
        ),
        {
            "id": race_id,
            "race_date": race_date,
            "stadium_number": stadium_number,
            "race_number": race_number,
        },
    )


def insert_program(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    closed_at_utc: datetime | None,
    title: str | None = "テストレース",
    distance_m: int | None = 1800,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_programs (race_id, fetch_id, closed_at_utc, title, distance_m)
            VALUES (:race_id, :fetch_id, :closed_at_utc, :title, :distance_m)
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "closed_at_utc": None if closed_at_utc is None else _naive_utc(closed_at_utc),
            "title": title,
            "distance_m": distance_m,
        },
    )


def insert_entry(session: Session, *, race_id: int, entry_number: int) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_entries (race_id, entry_number)
            VALUES (:race_id, :entry_number)
            """
        ),
        {"race_id": race_id, "entry_number": entry_number},
    )


def insert_entry_program(
    session: Session,
    *,
    race_id: int,
    entry_number: int,
    fetch_id: int,
    racer_number: int | None,
    racer_name: str | None,
    average_st: float | None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO entry_programs (
                race_id, entry_number, fetch_id, racer_number, racer_name, average_st
            ) VALUES (
                :race_id, :entry_number, :fetch_id, :racer_number, :racer_name, :average_st
            )
            """
        ),
        {
            "race_id": race_id,
            "entry_number": entry_number,
            "fetch_id": fetch_id,
            "racer_number": racer_number,
            "racer_name": racer_name,
            "average_st": average_st,
        },
    )


def insert_preview(
    session: Session,
    *,
    race_id: int,
    entry_number: int,
    fetch_id: int,
    exhibition_time_sec: float | None,
    exhibition_st: float | None,
    exhibition_course: int | None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO entry_previews (
                race_id, entry_number, fetch_id,
                exhibition_time_sec, exhibition_st, exhibition_course
            ) VALUES (
                :race_id, :entry_number, :fetch_id,
                :exhibition_time_sec, :exhibition_st, :exhibition_course
            )
            """
        ),
        {
            "race_id": race_id,
            "entry_number": entry_number,
            "fetch_id": fetch_id,
            "exhibition_time_sec": exhibition_time_sec,
            "exhibition_st": exhibition_st,
            "exhibition_course": exhibition_course,
        },
    )


def insert_weather(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    phase: str,
    wind_speed_mps: float | None,
    wave_height_cm: float | None,
    water_temperature_c: float | None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_weather (
                race_id, fetch_id, phase, wind_speed_mps, wave_height_cm, water_temperature_c
            ) VALUES (
                :race_id, :fetch_id, :phase, :wind_speed_mps, :wave_height_cm, :water_temperature_c
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "phase": phase,
            "wind_speed_mps": wind_speed_mps,
            "wave_height_cm": wave_height_cm,
            "water_temperature_c": water_temperature_c,
        },
    )


def insert_conditions(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    is_fixed_entry: bool | None = False,
    has_stabilizer: bool | None = False,
    is_cancelled: bool | None = False,
    withdrawn_entries: str = "[]",
) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_conditions (
                race_id, fetch_id, is_fixed_entry, has_stabilizer, is_cancelled, withdrawn_entries
            ) VALUES (
                :race_id, :fetch_id, :is_fixed_entry, :has_stabilizer, :is_cancelled,
                CAST(:withdrawn_entries AS JSON)
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "is_fixed_entry": is_fixed_entry,
            "has_stabilizer": has_stabilizer,
            "is_cancelled": is_cancelled,
            "withdrawn_entries": withdrawn_entries,
        },
    )


def insert_odds_snapshot(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    source_updated_at_utc: datetime | None,
    is_closing: bool | None = False,
    page_kind: str = "odds3t",
) -> None:
    session.execute(
        text(
            """
            INSERT INTO odds_snapshots (
                race_id, fetch_id, source_updated_at_utc, is_closing, page_kind
            ) VALUES (
                :race_id, :fetch_id, :source_updated_at_utc, :is_closing, :page_kind
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "source_updated_at_utc": (
                None if source_updated_at_utc is None else _naive_utc(source_updated_at_utc)
            ),
            "is_closing": is_closing,
            "page_kind": page_kind,
        },
    )


def insert_trifecta_odds(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    first_entry: int,
    second_entry: int,
    third_entry: int,
    odds: float | None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO trifecta_odds (
                race_id, fetch_id, first_entry, second_entry, third_entry, odds
            ) VALUES (
                :race_id, :fetch_id, :first_entry, :second_entry, :third_entry, :odds
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "first_entry": first_entry,
            "second_entry": second_entry,
            "third_entry": third_entry,
            "odds": odds,
        },
    )


def insert_race_result(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    technique_label: str | None,
    refund_entries: str = "[]",
    result_status: str | None = "finished",
) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_results (
                race_id, fetch_id, technique_label, refund_entries, result_status
            ) VALUES (
                :race_id, :fetch_id, :technique_label, CAST(:refund_entries AS JSON), :result_status
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "technique_label": technique_label,
            "refund_entries": refund_entries,
            "result_status": result_status,
        },
    )


def insert_entry_result(
    session: Session,
    *,
    race_id: int,
    entry_number: int,
    fetch_id: int,
    actual_course: int | None,
    actual_st: float | None,
    race_time_sec: float | None = None,
    place_code: int | None,
    place_label: str | None = None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO entry_results (
                race_id, entry_number, fetch_id, actual_course, actual_st, race_time_sec, place_code, place_label
            ) VALUES (
                :race_id, :entry_number, :fetch_id, :actual_course, :actual_st, :race_time_sec, :place_code, :place_label
            )
            """
        ),
        {
            "race_id": race_id,
            "entry_number": entry_number,
            "fetch_id": fetch_id,
            "actual_course": actual_course,
            "actual_st": actual_st,
            "race_time_sec": race_time_sec,
            "place_code": place_code,
            "place_label": place_label,
        },
    )


def insert_payout(
    session: Session,
    *,
    race_id: int,
    fetch_id: int,
    bet_type: str,
    item_index: int,
    combination: str | None,
    amount_yen: int | None,
    popularity: int | None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO payouts (
                race_id, fetch_id, bet_type, item_index, combination, amount_yen, popularity
            ) VALUES (
                :race_id, :fetch_id, :bet_type, :item_index, :combination, :amount_yen, :popularity
            )
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "bet_type": bet_type,
            "item_index": item_index,
            "combination": combination,
            "amount_yen": amount_yen,
            "popularity": popularity,
        },
    )


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
