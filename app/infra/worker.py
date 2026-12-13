import asyncio
import logging
import signal
import sys
from contextlib import suppress
from uuid import UUID

from aiokafka import AIOKafkaConsumer, TopicPartition
from pydantic import TypeAdapter, ValidationError

from app.config import Settings, get_settings
from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished
from app.core.usecases.handle_message_published import HandleMessagePublishedUsecase
from app.infra.kafka import run_with_retry
from app.logger import configure_logging, setup_logger

logger = setup_logger(__name__)
message_decoder = TypeAdapter(Event[MessagePublished])


class WorkerStreamHandler(logging.StreamHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        # StreamHandler normally swallows write failures, allowing an incorrect commit.
        if record.name == __name__:
            raise OSError("Could not write worker log") from sys.exception()
        super().handleError(record)


def log_message(message_id: UUID, text: str) -> None:
    logger.info("message_received", id=str(message_id), text=text)


def decode(value: bytes | None) -> Event[MessagePublished] | None:
    try:
        return message_decoder.validate_json(value or b"", strict=True)
    except ValidationError:
        return None


async def consume(settings: Settings) -> None:
    handler = HandleMessagePublishedUsecase(log_message)
    consumer = AIOKafkaConsumer(
        settings.KAFKA_TOPIC,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=settings.KAFKA_GROUP_ID,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    try:
        await consumer.start()
        async for record in consumer:
            event = decode(record.value)
            if event is None or not handler.execute(event):
                logger.warning(
                    "invalid_message",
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
    await run_with_retry(settings, lambda: consume(settings))


async def main() -> None:
    settings = get_settings()
    configure_logging("INFO", json_logs=True, handler=WorkerStreamHandler(sys.stdout))
    task = asyncio.create_task(run(settings))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    with suppress(asyncio.CancelledError):
        await task


if __name__ == "__main__":
    asyncio.run(main())
