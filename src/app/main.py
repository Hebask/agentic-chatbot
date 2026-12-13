from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.api.routes import auth, chat, health, notes, tasks
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.logging import request_logger, setup_logging
from app.core.rate_limit import RateLimiter
from app.db.init_db import init_db
from app.db.session import build_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        settings.validate_runtime()
        setup_logging()
        engine = build_engine(settings.database_url)
        try:
            init_db(engine)
            application.state.session_factory = sessionmaker(engine, autoflush=False)
            application.state.auth_limiter = RateLimiter(settings.auth_rate_limit_per_minute)
            application.state.chat_limiter = RateLimiter(
                settings.chat_rate_limit_per_minute,
                per_user_limit=settings.chat_rate_limit_per_user_per_minute,
            )
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug and settings.app_env == "development",
        lifespan=lifespan,
    )
    application.state.settings = settings

    @application.exception_handler(AppException)
    async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
            headers=headers,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"type": item["type"], "loc": item["loc"], "msg": item["msg"]}
                    for item in exc.errors()
                ],
            },
        )

    @application.exception_handler(SQLAlchemyError)
    async def database_error_handler(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        request_logger.warning("database_error", extra={"fields": {"error": type(exc).__name__}})
        return JSONResponse(
            status_code=503,
            content={"detail": "Database could not complete the request"},
        )

    @application.middleware("http")
    async def log_http(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            if application.debug:
                raise
            request_logger.error("request_error", extra={"fields": {"error": type(exc).__name__}})
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        request_logger.info(
            "request_completed",
            extra={
                "fields": {
                    "method": request.method,
                    "route": getattr(request.scope.get("route"), "path", "unmatched"),
                    "status": response.status_code,
                    "duration_ms": round((monotonic() - started) * 1000, 2),
                },
            },
        )
        return response

    for router in (health.router, auth.router, chat.router, tasks.router, notes.router):
        application.include_router(router)
    return application


app = create_app()
