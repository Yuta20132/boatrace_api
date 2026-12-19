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
        for table in ("race_programs", "races", "stadiums", "source_fetches"):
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
        for table in ("race_programs", "races", "source_fetches"):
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
) -> None:
    session.execute(
        text(
            """
            INSERT INTO race_programs (race_id, fetch_id, closed_at_utc, title, distance_m)
            VALUES (:race_id, :fetch_id, :closed_at_utc, 'テストレース', 1800)
            """
        ),
        {
            "race_id": race_id,
            "fetch_id": fetch_id,
            "closed_at_utc": None if closed_at_utc is None else _naive_utc(closed_at_utc),
        },
    )


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
