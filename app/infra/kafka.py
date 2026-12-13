import asyncio
from collections.abc import Awaitable, Callable

from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError, for_code
from pydantic import TypeAdapter

from app.config import Settings
from app.core.dtos.message import Message
from app.core.exceptions import PublicationError
from app.logger import setup_logger

logger = setup_logger(__name__)
message_codec = TypeAdapter(Message)
ACK_TIMEOUT = 5


async def ensure_topic(settings: Settings) -> None:
    admin = AIOKafkaAdminClient(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS, request_timeout_ms=5000
    )
    try:
        await admin.start()
        response = await admin.create_topics([NewTopic(settings.KAFKA_TOPIC, 1, 1)])
        code = response.get_item("topic_errors")[0][1]
        if code and code != TopicAlreadyExistsError.errno:
            raise for_code(code)()
    finally:
        await admin.close()


async def run_with_retry(settings: Settings, operation: Callable[[], Awaitable[None]]) -> None:
    delay = 0.25
    while True:
        try:
            await ensure_topic(settings)
            await operation()
            return
        except (KafkaError, OSError) as exc:
            logger.warning("kafka_retry", error=type(exc).__name__, delay=delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 5)


class KafkaPublisher:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.producer: AIOKafkaProducer | None = None
        self.ready = asyncio.Event()

    async def run(self) -> None:
        await run_with_retry(self.settings, self._serve)

    async def _serve(self) -> None:
        producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.KAFKA_BOOTSTRAP_SERVERS,
            acks="all",
            request_timeout_ms=5000,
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

    async def publish(self, message: Message) -> None:
        if self.producer is None:
            raise PublicationError
        try:
            async with asyncio.timeout(ACK_TIMEOUT):
                await self.producer.send_and_wait(
                    self.settings.KAFKA_TOPIC, message_codec.dump_json(message)
                )
        except (KafkaError, OSError) as exc:
            raise PublicationError from exc
