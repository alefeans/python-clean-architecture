import re

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from app.config import DNS_LABEL, Env, Settings
from app.core.exceptions import DomainException
from app.infra.api.extensions import domain_exception_handler, validation_exception_handler
from app.infra.api.lifespan import lifespan
from app.infra.api.routers import root, v1
from app.logger import configure_logging
from app.telemetry import configure_tracing


def create_instance(settings: Settings) -> FastAPI:
    app = FastAPI(
        debug=settings.APP_DEBUG,
        title=settings.APP_TITLE,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    app.state.settings = settings
    if origins := settings.CORS_ALLOW_ORIGINS:
        patterns = [
            re.escape(origin).replace(r"\*", DNS_LABEL) for origin in origins if "*" in origin
        ]
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[origin for origin in origins if "*" not in origin],
            allow_origin_regex="|".join(patterns) or None,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )
    return app


def register_routers(app: FastAPI) -> FastAPI:
    app.include_router(root.router)
    app.include_router(v1.router, prefix="/api/v1")
    return app


def register_extensions(app: FastAPI) -> FastAPI:
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(DomainException, domain_exception_handler)  # ty: ignore[invalid-argument-type]
    return app


def register_telemetry(app: FastAPI, settings: Settings) -> FastAPI:
    configure_logging(settings.LOG_LEVEL, json_logs=settings.ENV == Env.PROD)
    configure_tracing(settings.APP_TITLE, settings.OTEL_EXPORTER_OTLP_ENDPOINT)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health-check")
    return app


def create_app(settings: Settings) -> FastAPI:
    app = create_instance(settings)
    return register_telemetry(register_routers(register_extensions(app)), settings)
