import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch
from uuid import uuid4

import pytest
from aiokafka import TopicPartition
from aiokafka.errors import KafkaConnectionError

from app.config import Settings
from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.exceptions import PublicationError
from app.infra.messaging import kafka
from app.infra.messaging.kafka import KafkaPublisher
from app.infra.workers import welcome_consumer

TOPIC = "user-events"


@pytest.fixture
def settings():
    return Settings(DB_URL="postgresql+asyncpg://localhost/test")


def user_created() -> Event[UserCreated]:
    return Event(
        id=uuid4(),
        event_type=UserCreated.EVENT_TYPE,
        version=UserCreated.VERSION,
        payload=UserCreated(user_id=str(uuid4())),
    )


async def test_publish_waits_for_ack(settings):
    publisher = KafkaPublisher(settings, TOPIC)
    publisher.producer = AsyncMock()
    ack, sent = asyncio.Event(), asyncio.Event()

    async def send(topic, value):
        sent.set()
        await ack.wait()

    publisher.producer.send_and_wait.side_effect = send
    event = user_created()
    task = asyncio.create_task(publisher.publish(event))
    async with asyncio.timeout(1):
        await sent.wait()
        assert not task.done()
        ack.set()
        await task
    topic, value = publisher.producer.send_and_wait.await_args.args
    assert topic == TOPIC
    assert json.loads(value) == {
        "id": str(event.id),
        "event_type": "user.created",
        "version": 1,
        "payload": {"user_id": event.payload.user_id},
    }


async def test_publisher_supports_other_payloads(settings):
    publisher = KafkaPublisher(settings, TOPIC)
    publisher.producer = AsyncMock()
    payload = {"items": [{"sku": "a", "quantity": 2}], "paid": True}
    event = Event(id=uuid4(), event_type="order.created", version=2, payload=payload)
    await publisher.publish(event)
    _, value = publisher.producer.send_and_wait.await_args.args
    assert json.loads(value)["payload"] == payload


async def test_publish_before_start_fails(settings):
    with pytest.raises(PublicationError):
        await KafkaPublisher(settings, TOPIC).publish(user_created())


@pytest.mark.parametrize("error", [KafkaConnectionError, TimeoutError])
async def test_publish_failure(settings, error):
    publisher = KafkaPublisher(settings, TOPIC)
    publisher.producer = AsyncMock()
    publisher.producer.send_and_wait.side_effect = error
    with pytest.raises(PublicationError):
        await publisher.publish(user_created())


async def test_ack_deadline(settings, monkeypatch):
    monkeypatch.setattr(kafka, "ACK_TIMEOUT_SECONDS", 0.01)
    publisher = KafkaPublisher(settings, TOPIC)
    publisher.producer = AsyncMock()

    async def stalled(*args):
        await asyncio.Event().wait()

    publisher.producer.send_and_wait.side_effect = stalled
    async with asyncio.timeout(1):
        with pytest.raises(PublicationError) as error:
            await publisher.publish(user_created())
    assert isinstance(error.value.__cause__, TimeoutError)


async def test_retry_delay_resets_after_healthy_session(settings):
    operation = AsyncMock(side_effect=[KafkaConnectionError, KafkaConnectionError, None])
    with (
        patch.object(kafka, "ensure_topic", new_callable=AsyncMock),
        patch.object(kafka, "monotonic", side_effect=[0, 0, 1, 61, 62]),
        patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep,
    ):
        await kafka.run_with_retry(settings, TOPIC, operation)
    assert sleep.await_args_list == [call(kafka.INITIAL_RETRY_DELAY_SECONDS)] * 2


async def test_retries_extra_transient_errors(settings):
    class DatabaseDown(Exception):
        pass

    operation = AsyncMock(side_effect=[DatabaseDown, None])
    with (
        patch.object(kafka, "ensure_topic", new_callable=AsyncMock),
        patch.object(asyncio, "sleep", new_callable=AsyncMock),
    ):
        await kafka.run_with_retry(settings, TOPIC, operation, retry_on=(DatabaseDown,))
    assert operation.await_count == 2


async def test_failed_notification_is_retried_before_commit(settings):
    event = user_created()
    record = SimpleNamespace(
        topic=settings.KAFKA_USER_TOPIC,
        partition=2,
        offset=7,
        value=kafka.event_encoder.dump_json(event),
    )
    first, second = MagicMock(), MagicMock()
    for consumer in (first, second):
        consumer.start = AsyncMock()
        consumer.stop = AsyncMock()
        consumer.commit = AsyncMock()
        consumer.__aiter__.return_value = [record]
    inbox = MagicMock()
    inbox.return_value.processed.add = AsyncMock()
    with (
        patch.object(kafka, "ensure_topic", new_callable=AsyncMock),
        patch.object(welcome_consumer, "InboxUnitOfWork", inbox),
        patch.object(welcome_consumer, "prune_periodically", new_callable=AsyncMock),
        patch.object(welcome_consumer, "AIOKafkaConsumer", side_effect=[first, second]),
        patch.object(
            welcome_consumer.LoggingWelcomeNotifier, "send", side_effect=[OSError, None]
        ) as send,
    ):
        async with asyncio.timeout(2):
            await welcome_consumer.run(settings)
    assert send.await_args_list == [call(event.payload.user_id, idempotency_key=event.id)] * 2
    first.commit.assert_not_awaited()
    first.stop.assert_awaited_once()
    second.commit.assert_awaited_once_with({TopicPartition(settings.KAFKA_USER_TOPIC, 2): 8})
    second.stop.assert_awaited_once()


def test_consumer_propagates_output_failure():
    import logging
    from unittest.mock import Mock

    stream = Mock()
    stream.write.side_effect = OSError
    record = logging.LogRecord(
        welcome_consumer.__name__, logging.INFO, __file__, 0, "sent", (), None
    )
    with pytest.raises(OSError):
        welcome_consumer.ConsumerStreamHandler(stream).handle(record)


async def test_pruning_survives_database_errors():
    failing = MagicMock()
    failing.return_value.execute = AsyncMock(side_effect=OSError)
    with (
        patch.object(welcome_consumer, "InboxUnitOfWork"),
        patch.object(welcome_consumer, "PruneProcessedEventsUsecase", failing),
        patch.object(asyncio, "sleep", AsyncMock(side_effect=[None, asyncio.CancelledError])),
        pytest.raises(asyncio.CancelledError),
    ):
        await welcome_consumer.prune_periodically(MagicMock())
    assert failing.return_value.execute.await_count == 2
