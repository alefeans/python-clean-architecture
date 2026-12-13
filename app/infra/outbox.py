"""Relay committed user events to Kafka, independently of the HTTP process."""

import asyncio
import signal
from contextlib import suppress
from typing import Final

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import col, select

from app.config import Settings, get_settings
from app.core.dtos.event import Event
from app.core.exceptions import PublicationError
from app.core.ports.event import EventPublisher
from app.infra.db import SessionMaker, create_sessionmaker
from app.infra.db.models.outbox import OutboxEvent
from app.infra.kafka import KafkaPublisher
from app.logger import configure_logging, setup_logger

logger = setup_logger(__name__)
POLL_SECONDS: Final = 1
RETRY_SECONDS: Final = 5


async def dispatch_one(sessions: SessionMaker, publisher: EventPublisher) -> bool:
    """Hold one row lock through the bounded send. Rollback leaves the event pending."""
    async with sessions.begin() as session:
        statement = (
            select(OutboxEvent)
            .order_by(col(OutboxEvent.created_at), col(OutboxEvent.id))
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = (await session.exec(statement)).first()
        if row is None:
            return False

        event = Event(
            id=row.id, event_type=row.event_type, version=row.version, payload=row.payload
        )
        await publisher.publish(event)
        await session.delete(row)

    logger.info("outbox_published", event_id=str(event.id), event_type=event.event_type)
    return True


async def relay(settings: Settings, sessions: SessionMaker) -> None:
    publisher = KafkaPublisher(
        settings.model_copy(update={"KAFKA_TOPIC": settings.KAFKA_USER_TOPIC})
    )
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(publisher.run())
        await publisher.ready.wait()
        while True:
            try:
                if not await dispatch_one(sessions, publisher):
                    await asyncio.sleep(POLL_SECONDS)
            except (PublicationError, DBAPIError, OSError) as exc:
                logger.warning("outbox_retry", error=type(exc).__name__)
                await asyncio.sleep(RETRY_SECONDS)


async def run(settings: Settings) -> None:
    engine = create_async_engine(str(settings.DB_URL))
    try:
        await relay(settings, create_sessionmaker(engine))
    finally:
        await engine.dispose()


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, json_logs=True)
    task = asyncio.create_task(run(settings))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    with suppress(asyncio.CancelledError):
        await task


if __name__ == "__main__":
    asyncio.run(main())
