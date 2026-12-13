import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any, Final

from fastapi import APIRouter, Request, Response

from app.infra.api.dependencies.database import Sessions
from app.infra.db import database_ready
from app.logger import setup_logger

router = APIRouter()
logger = setup_logger(__name__)
PROBE_TIMEOUT_SECONDS: Final = 3
_cleaning_up: set[asyncio.Task[bool]] = set()


@dataclass
class HealthCheck:
    title: str
    description: str
    version: str
    status: str
    database: bool
    kafka: bool


async def probe(name: str, check: Coroutine[Any, Any, bool]) -> bool:
    task = asyncio.create_task(check)
    try:
        done, _ = await asyncio.wait({task}, timeout=PROBE_TIMEOUT_SECONDS)
        if done:
            return task.result()
        logger.warning("health_check_timeout", dependency=name)
        return False
    finally:
        # asyncio.timeout waits for driver cleanup, which can outlast the HTTP deadline.
        # Keep cancelled tasks alive until their connections finish closing.
        if not task.done():
            _cleaning_up.add(task)
            task.add_done_callback(_cleaning_up.discard)
            task.cancel()


@router.get("/health-check/live", tags=["Health Check"], summary="Check API liveness")
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get(
    "/health-check/ready",
    tags=["Health Check"],
    summary="Check PostgreSQL and Kafka readiness",
    responses={503: {"model": HealthCheck, "description": "A dependency is unavailable"}},
)
async def readiness(request: Request, response: Response, sessions: Sessions) -> HealthCheck:
    state = request.app.state
    database, kafka = await asyncio.gather(
        probe("database", database_ready(sessions)),
        probe("kafka", state.publisher.is_ready()),
    )
    healthy = database and kafka
    if not healthy:
        response.status_code = 503
    response.headers["Cache-Control"] = "no-store"
    return HealthCheck(
        title=state.settings.APP_TITLE,
        description=state.settings.APP_DESCRIPTION,
        version=state.settings.APP_VERSION,
        status="healthy" if healthy else "unhealthy",
        database=database,
        kafka=kafka,
    )
