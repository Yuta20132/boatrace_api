from collections.abc import Generator
from datetime import UTC, datetime

from fastapi import Depends, Query, status
from sqlalchemy.orm import Session

from boatrace_api.database import create_db_session
from boatrace_api.errors import APIError


def get_now_utc() -> datetime:
    return datetime.now(UTC)


def get_as_of(
    as_of: datetime | None = Query(
        default=None,
        description="参照時刻 (タイムゾーン付きISO 8601)。省略時はリクエスト開始時刻。",
    ),
    now_utc: datetime = Depends(get_now_utc),
) -> datetime:
    if as_of is None:
        return now_utc
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_parameter",
            message="as_ofはタイムゾーン付きISO 8601形式で指定してください。",
        )
    as_of_utc = as_of.astimezone(UTC)
    if as_of_utc > now_utc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_parameter",
            message="as_ofに未来の時刻は指定できません。",
        )
    return as_of_utc


def require_auth() -> None:
    """Placeholder authentication dependency (implemented in Phase 5)."""
    return None


def get_db() -> Generator[Session, None, None]:
    yield from create_db_session()
