import asyncio
import logging
import signal
import sys
from contextlib import suppress

from aiokafka import AIOKafkaConsumer, TopicPartition
from pydantic import TypeAdapter

from app.config import Settings, get_settings
from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished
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


def handle(event: Event[MessagePublished]) -> None:
    logger.info("message_received", id=str(event.id), text=event.payload.text)


async def consume(settings: Settings) -> None:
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
            try:
                event = message_decoder.validate_json(record.value or b"", strict=True)
                if (
                    event.event_type != MessagePublished.EVENT_TYPE
                    or event.version != MessagePublished.VERSION
                ):
                    raise ValueError("Unsupported event type or version")
                if not event.payload.text.strip():
                    raise ValueError("Blank text")
            except ValueError:
                logger.warning(
                    "invalid_message",
                    topic=record.topic,
                    partition=record.partition,
                    offset=record.offset,
                )
            else:
                handle(event)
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
