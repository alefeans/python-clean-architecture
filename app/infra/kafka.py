import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic
from typing import Any, Final

from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError, for_code
from pydantic import TypeAdapter

from app.config import Settings
from app.core.dtos.event import Event
from app.core.exceptions import PublicationError
from app.logger import setup_logger

logger = setup_logger(__name__)
event_encoder = TypeAdapter(Event[Any])

ACK_TIMEOUT_SECONDS: Final = 5
READINESS_CACHE_SECONDS: Final = 2
REQUEST_TIMEOUT_MS: Final = 5_000
INITIAL_RETRY_DELAY_SECONDS: Final = 0.25
MAX_RETRY_DELAY_SECONDS: Final = 5
RETRY_MULTIPLIER: Final = 2
TOPIC_PARTITIONS: Final = 1
TOPIC_REPLICATION_FACTOR: Final = 1


@asynccontextmanager
async def admin_client(settings: Settings) -> AsyncGenerator[AIOKafkaAdminClient]:
    admin = AIOKafkaAdminClient(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        request_timeout_ms=REQUEST_TIMEOUT_MS,
    )
    try:
        await admin.start()
        yield admin
    finally:
        await admin.close()


async def ensure_topic(settings: Settings) -> None:
    async with admin_client(settings) as admin:
        topic = NewTopic(
            settings.KAFKA_TOPIC,
            num_partitions=TOPIC_PARTITIONS,
            replication_factor=TOPIC_REPLICATION_FACTOR,
        )
        response = await admin.create_topics([topic])
        [(name, code, *details)] = response.get_item("topic_errors")
        if code and code != TopicAlreadyExistsError.errno:
            raise for_code(code)(name, *details)


async def run_with_retry(settings: Settings, operation: Callable[[], Awaitable[None]]) -> None:
    delay = INITIAL_RETRY_DELAY_SECONDS
    while True:
        started = None
        try:
            await ensure_topic(settings)
            started = monotonic()
            await operation()
            return
        except (KafkaError, OSError) as exc:
            if started is not None and monotonic() - started >= MAX_RETRY_DELAY_SECONDS:
                delay = INITIAL_RETRY_DELAY_SECONDS
            logger.warning("kafka_retry", error=type(exc).__name__, delay=delay)
            await asyncio.sleep(delay)
            delay = min(delay * RETRY_MULTIPLIER, MAX_RETRY_DELAY_SECONDS)


class KafkaPublisher:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.producer: AIOKafkaProducer | None = None
        self.ready = asyncio.Event()
        self._probe_lock = asyncio.Lock()
        self._probe_expires = 0.0
        self._probe_result = False

    async def is_ready(self) -> bool:
        if not self.ready.is_set():
            return False
        async with self._probe_lock:
            if monotonic() >= self._probe_expires:
                self._probe_result = await self._probe_topic()
                self._probe_expires = monotonic() + READINESS_CACHE_SECONDS
            return self._probe_result

    async def _probe_topic(self) -> bool:
        try:
            async with (
                asyncio.timeout(ACK_TIMEOUT_SECONDS),
                admin_client(self.settings) as admin,
            ):
                return self.settings.KAFKA_TOPIC in await admin.list_topics()
        except KafkaError, OSError:
            return False

    async def run(self) -> None:
        await run_with_retry(self.settings, self._serve)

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
                await self.producer.send_and_wait(
                    self.settings.KAFKA_TOPIC, event_encoder.dump_json(event)
                )
        except (KafkaError, OSError) as exc:
            raise PublicationError from exc
