from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.openapi.utils import get_openapi

from boatrace_api.database import dispose_engine
from boatrace_api.errors import register_exception_handlers
from boatrace_api.routers import (
    analyses,
    evidence,
    health,
    odds,
    paper,
    predictions,
    races,
    results,
    stadiums,
)

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    yield
    dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="boatrace_api",
        version="0.1.0",
        description="競艇の開催一覧・出走表・展示・予測確率・解説・確定結果を参照する読み取り専用API。",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next: Any) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:12]}"
        request.state.request_id = request_id
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    register_exception_handlers(app)

    for router in (
        health.router,
        stadiums.router,
        races.router,
        predictions.router,
        analyses.router,
        evidence.router,
        odds.router,
        paper.router,
        results.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )
        # RequestValidationError is mapped to HTTP 400 invalid_parameter, so strip FastAPI's default 422.
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if isinstance(operation, dict):
                    responses = operation.get("responses", {})
                    responses.pop("422", None)
        components = schema.get("components", {}).get("schemas", {})
        components.pop("HTTPValidationError", None)
        components.pop("ValidationError", None)
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
