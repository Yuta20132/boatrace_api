from typing import Any, NoReturn

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from boatrace_api.schemas.common import ErrorDetail, ErrorResponse


class APIError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorResponse,
        "description": "不正なパラメータ (invalid_parameter)",
    },
    401: {
        "model": ErrorResponse,
        "description": "未認証 (unauthorized)",
    },
    403: {
        "model": ErrorResponse,
        "description": "権限不足 (forbidden)",
    },
    404: {
        "model": ErrorResponse,
        "description": "対象が存在しない (not_found)",
    },
    503: {
        "model": ErrorResponse,
        "description": "データベース接続障害 (database_unavailable)",
    },
}


def raise_database_unavailable(exc: Exception | None = None) -> NoReturn:
    error = APIError(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        code="database_unavailable",
        message="データベースに接続できません。",
    )
    if exc is None:
        raise error
    raise error from exc


def _get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "req_unknown")


def _build_error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            request_id=_get_request_id(request),
        )
    )
    return JSONResponse(status_code=status_code, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
        return _build_error_response(
            request=request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        first_error = exc.errors()[0] if exc.errors() else None
        if first_error is not None:
            loc = ".".join(str(part) for part in first_error.get("loc", []) if part != "query")
            msg = first_error.get("msg", "パラメータが不正です。")
            message = f"{loc}: {msg}" if loc else msg
        else:
            message = "パラメータが不正です。"
        return _build_error_response(
            request=request,
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_parameter",
            message=message,
        )

    @app.exception_handler(OperationalError)
    @app.exception_handler(SQLAlchemyError)
    async def db_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        return _build_error_response(
            request=request,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="database_unavailable",
            message="データベースに接続できません。",
        )
