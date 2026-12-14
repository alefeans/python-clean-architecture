from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.infra.db import create_sessionmaker
from app.logger import setup_logger

logger = setup_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings: Settings = app.state.settings
    logger.info("app_starting", env=settings.ENV)

    engine = create_async_engine(str(settings.DB_URL))
    # shortcut: OTel declares sqlalchemy < 2.1 but works on 2.1; drop skip_dep_check once it supports 2.1
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine, skip_dep_check=True)
    app.state.sessionmaker = create_sessionmaker(engine)
    logger.info("db_engine_created")
    # Connects lazily. Short timeouts keep logins fast when Redis is down (throttling fails open).
    app.state.redis = Redis.from_url(
        settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1
    )

    try:
        yield
    finally:
        await app.state.redis.aclose()
        await engine.dispose()
        SQLAlchemyInstrumentor().uninstrument()
        logger.info("db_engine_disposed")
        logger.info("app_stopped")
