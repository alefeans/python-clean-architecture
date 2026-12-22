import asyncio
import logging
import signal
import sys
from contextlib import suppress
from datetime import UTC, datetime
from typing import Final

from aiokafka import AIOKafkaConsumer, TopicPartition
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings, get_settings
from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.usecases.user.welcome_new_user import WelcomeNewUserUsecase, WelcomeResult
from app.infra.db import SessionMaker, create_sessionmaker
from app.infra.db.repositories.inbox import ProcessedEventRepository
from app.infra.db.unit_of_work.inbox import InboxUnitOfWork
from app.infra.messaging.kafka import TOPIC_RETENTION, run_with_retry
from app.infra.notifications.welcome import LoggingWelcomeNotifier
from app.logger import configure_logging, setup_logger

logger = setup_logger(__name__)
PRUNE_INTERVAL_SECONDS: Final = 3600
event_decoder = TypeAdapter(Event[UserCreated])


class ConsumerStreamHandler(logging.StreamHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        # StreamHandler normally swallows write failures, allowing an incorrect commit.
        if record.name == __name__:
            raise OSError("Could not write consumer log") from sys.exception()
        super().handleError(record)


def decode(value: bytes | None) -> Event[UserCreated] | None:
    try:
        return event_decoder.validate_json(value or b"", strict=True)
    except ValidationError:
        return None


async def consume(settings: Settings, sessions: SessionMaker) -> None:
    notifier = LoggingWelcomeNotifier(logger)
    consumer = AIOKafkaConsumer(
        settings.KAFKA_USER_TOPIC,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=settings.KAFKA_GROUP_ID,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    try:
        await consumer.start()
        async for record in consumer:
            if (event := decode(record.value)) is None:
                result = WelcomeResult.UNSUPPORTED
            else:
                usecase = WelcomeNewUserUsecase(InboxUnitOfWork(sessions()), notifier)
                result = await usecase.execute(event)
                if result == WelcomeResult.DUPLICATE:
                    logger.info("duplicate_event_skipped", event_id=str(event.id))
            if result == WelcomeResult.UNSUPPORTED:
                logger.warning(
                    "invalid_event",
                    topic=record.topic,
                    partition=record.partition,
                    offset=record.offset,
                )
            partition = TopicPartition(record.topic, record.partition)
            await consumer.commit({partition: record.offset + 1})
    finally:
        await consumer.stop()


async def prune_processed_events(sessions: SessionMaker) -> int:
    """Forget events older than the topic retention, which Kafka can no longer redeliver."""
    async with sessions() as session, session.begin():
        cutoff = datetime.now(UTC) - TOPIC_RETENTION
        return await ProcessedEventRepository(session).remove_older_than(cutoff)


async def prune_periodically(sessions: SessionMaker) -> None:
    while True:
        try:
            if removed := await prune_processed_events(sessions):
                logger.info("processed_events_pruned", count=removed)
        except (DBAPIError, OSError) as exc:
            logger.warning("prune_retry", error=type(exc).__name__)
        await asyncio.sleep(PRUNE_INTERVAL_SECONDS)


async def run(settings: Settings) -> None:
    engine = create_async_engine(str(settings.DB_URL))
    sessions = create_sessionmaker(engine)
    try:
        async with asyncio.TaskGroup() as tasks:
            # Rejoin from committed offsets after any transient Kafka or database failure.
            tasks.create_task(
                run_with_retry(
                    settings,
                    settings.KAFKA_USER_TOPIC,
                    lambda: consume(settings, sessions),
                    retry_on=(DBAPIError,),
                )
            )
            tasks.create_task(prune_periodically(sessions))
    finally:
        await engine.dispose()


async def main() -> None:
    settings = get_settings()
    configure_logging("INFO", json_logs=True, handler=ConsumerStreamHandler(sys.stdout))
    task = asyncio.create_task(run(settings))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    with suppress(asyncio.CancelledError):
        await task
    logger.info("welcome_consumer_stopped")


if __name__ == "__main__":
    asyncio.run(main())
