import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from time import monotonic
from typing import Any, Final

from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError, for_code
from pydantic import TypeAdapter

from app.config import Settings
from app.core.dtos.event import Event
from app.logger import setup_logger

logger = setup_logger(__name__)
event_encoder = TypeAdapter(Event[Any])

ACK_TIMEOUT_SECONDS: Final = 5
REQUEST_TIMEOUT_MS: Final = 5_000
INITIAL_RETRY_DELAY_SECONDS: Final = 0.25
MAX_RETRY_DELAY_SECONDS: Final = 5
RETRY_MULTIPLIER: Final = 2
TOPIC_PARTITIONS: Final = 1
TOPIC_REPLICATION_FACTOR: Final = 1
TOPIC_RETENTION: Final = timedelta(days=7)


class PublicationError(Exception):
    """Message delivery could not be confirmed."""


async def ensure_topic(settings: Settings, topic: str) -> None:
    admin = AIOKafkaAdminClient(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        request_timeout_ms=REQUEST_TIMEOUT_MS,
    )
    try:
        await admin.start()
        new_topic = NewTopic(
            topic,
            num_partitions=TOPIC_PARTITIONS,
            replication_factor=TOPIC_REPLICATION_FACTOR,
            topic_configs={"retention.ms": str(int(TOPIC_RETENTION.total_seconds() * 1000))},
        )
        response = await admin.create_topics([new_topic])
        [(name, code, *details)] = response.get_item("topic_errors")
        if code and code != TopicAlreadyExistsError.errno:
            raise for_code(code)(name, *details)
    finally:
        await admin.close()


async def run_with_retry(
    settings: Settings,
    topic: str,
    operation: Callable[[], Awaitable[None]],
    retry_on: tuple[type[Exception], ...] = (),
) -> None:
    delay = INITIAL_RETRY_DELAY_SECONDS
    while True:
        started = None
        try:
            await ensure_topic(settings, topic)
            started = monotonic()
            await operation()
            return
        except (KafkaError, OSError, *retry_on) as exc:
            if started is not None and monotonic() - started >= MAX_RETRY_DELAY_SECONDS:
                delay = INITIAL_RETRY_DELAY_SECONDS
            logger.warning("kafka_retry", error=type(exc).__name__, delay=delay)
            await asyncio.sleep(delay)
            delay = min(delay * RETRY_MULTIPLIER, MAX_RETRY_DELAY_SECONDS)


class KafkaPublisher:
    def __init__(self, settings: Settings, topic: str):
        self.settings = settings
        self.topic = topic
        self.producer: AIOKafkaProducer | None = None
        self.ready = asyncio.Event()

    async def run(self) -> None:
        await run_with_retry(self.settings, self.topic, self._serve)

    async def _serve(self) -> None:
        producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.KAFKA_BOOTSTRAP_SERVERS,
            acks="all",
            request_timeout_ms=REQUEST_TIMEOUT_MS,
        )
        try:
            await producer.start()
            self.producer = producer
            self.ready.set()
            await asyncio.Future()
        finally:
            self.ready.clear()
            self.producer = None
            await producer.stop()

    async def publish[T](self, event: Event[T]) -> None:
        if self.producer is None:
            raise PublicationError
        try:
            async with asyncio.timeout(ACK_TIMEOUT_SECONDS):
                await self.producer.send_and_wait(self.topic, event_encoder.dump_json(event))
        except (KafkaError, OSError) as exc:
            raise PublicationError from exc
