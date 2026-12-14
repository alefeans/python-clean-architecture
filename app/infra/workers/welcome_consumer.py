import asyncio
import logging
import signal
import sys
from contextlib import suppress

from aiokafka import AIOKafkaConsumer, TopicPartition
from pydantic import TypeAdapter, ValidationError

from app.config import Settings, get_settings
from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.usecases.user.handle_user_created import HandleUserCreatedUsecase
from app.infra.messaging.kafka import run_with_retry
from app.infra.notifications.welcome import LoggingWelcomeNotifier
from app.logger import configure_logging, setup_logger

logger = setup_logger(__name__)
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


async def consume(settings: Settings) -> None:
    handler = HandleUserCreatedUsecase(LoggingWelcomeNotifier(logger))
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
            event = decode(record.value)
            if event is None or not await handler.execute(event):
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


async def run(settings: Settings) -> None:
    # Rejoin from committed offsets after any transient failure.
    await run_with_retry(settings, settings.KAFKA_USER_TOPIC, lambda: consume(settings))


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
