import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from aiokafka.errors import KafkaConnectionError

from app.config import Settings
from app.core.exceptions import PublicationError
from app.core.usecases.publish_message import PublishMessageUsecase
from app.infra.kafka import KafkaPublisher


async def test_publish_waits_for_ack(settings):
    publisher = KafkaPublisher(settings)
    producer = AsyncMock()
    publisher.producer = producer
    ack = asyncio.Event()
    sent = asyncio.Event()

    async def send(topic, value):
        sent.set()
        await ack.wait()

    producer.send_and_wait.side_effect = send
    task = asyncio.create_task(PublishMessageUsecase(publisher).execute("hello"))
    async with asyncio.timeout(1):
        await sent.wait()
        assert not task.done()
        ack.set()
        message_id = await task
    producer.send_and_wait.assert_awaited_once()
    topic, value = producer.send_and_wait.await_args.args
    assert topic == settings.KAFKA_TOPIC
    assert json.loads(value) == {
        "id": str(message_id),
        "event_type": "message.published",
        "version": 1,
        "payload": {"text": "hello"},
    }


async def test_publisher_supports_other_payloads(settings):
    from uuid import uuid4

    from app.core.dtos.event import Event

    publisher = KafkaPublisher(settings)
    publisher.producer = AsyncMock()
    payload = {"items": [{"sku": "a", "quantity": 2}], "paid": True}
    event = Event(id=uuid4(), event_type="order.created", version=2, payload=payload)
    await publisher.publish(event)
    _, value = publisher.producer.send_and_wait.await_args.args
    assert json.loads(value) == {
        "id": str(event.id),
        "event_type": "order.created",
        "version": 2,
        "payload": payload,
    }


@pytest.mark.parametrize("error", [KafkaConnectionError, TimeoutError])
async def test_publish_failure(settings, error):
    publisher = KafkaPublisher(settings)
    publisher.producer = AsyncMock()
    publisher.producer.send_and_wait.side_effect = error
    with pytest.raises(PublicationError):
        await PublishMessageUsecase(publisher).execute("hello")


@pytest.fixture
def settings():
    return Settings(DB_URL="postgresql+asyncpg://localhost/test")


async def test_ack_deadline(settings, monkeypatch):
    monkeypatch.setattr("app.infra.kafka.ACK_TIMEOUT_SECONDS", 0.01)
    publisher = KafkaPublisher(settings)
    publisher.producer = AsyncMock()

    async def stalled(*args):
        await asyncio.Event().wait()

    publisher.producer.send_and_wait.side_effect = stalled
    async with asyncio.timeout(1):
        with pytest.raises(PublicationError) as error:
            await PublishMessageUsecase(publisher).execute("hello")
    assert isinstance(error.value.__cause__, TimeoutError)


async def test_failed_record_is_retried_before_commit(settings):
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    from aiokafka import TopicPartition

    from app.infra import worker

    record = SimpleNamespace(
        topic=settings.KAFKA_TOPIC,
        partition=2,
        offset=7,
        value=(
            b'{"id":"7a85e39e-7af5-4ed7-97c1-1d3b53af8f64",'
            b'"event_type":"message.published","version":1,"payload":{"text":"hello"}}'
        ),
    )
    first, second = MagicMock(), MagicMock()
    for consumer in (first, second):
        consumer.start = AsyncMock()
        consumer.stop = AsyncMock()
        consumer.commit = AsyncMock()
        consumer.__aiter__.return_value = [record]
    with (
        patch("app.infra.kafka.ensure_topic", new_callable=AsyncMock),
        patch.object(worker, "AIOKafkaConsumer", side_effect=[first, second]),
        patch.object(
            worker.LoggingMessageRecorder, "record", side_effect=[OSError, None]
        ) as record_message,
    ):
        async with asyncio.timeout(2):
            await worker.run(settings)
    assert record_message.call_count == 2
    first.commit.assert_not_awaited()
    first.stop.assert_awaited_once()
    second.commit.assert_awaited_once_with({TopicPartition(settings.KAFKA_TOPIC, 2): 8})
    second.stop.assert_awaited_once()


def test_worker_propagates_output_failure():
    import logging
    from unittest.mock import Mock

    from app.infra import worker

    stream = Mock()
    stream.write.side_effect = OSError
    record = logging.LogRecord(
        worker.__name__, logging.INFO, __file__, 0, "received", (), None
    )
    with pytest.raises(OSError):
        worker.WorkerStreamHandler(stream).handle(record)


async def test_retry_delay_resets_after_healthy_session(settings):
    from unittest.mock import call, patch

    from app.infra import kafka

    operation = AsyncMock(side_effect=[KafkaConnectionError, KafkaConnectionError, None])
    with (
        patch.object(kafka, "ensure_topic", new_callable=AsyncMock),
        patch.object(kafka, "monotonic", side_effect=[0, 0, 1, 61, 62]),
        patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep,
    ):
        await kafka.run_with_retry(settings, operation)
    assert sleep.await_args_list == [call(kafka.INITIAL_RETRY_DELAY_SECONDS)] * 2


@pytest.mark.parametrize(
    "text", ["", " \n", "\x1c", "a" * 100_001], ids=["empty", "blank", "control", "long"]
)
def test_invalid_text_rejected_in_core(text):
    from app.core.dtos.message import MessagePublished, PublishRequest

    for dto in (PublishRequest, MessagePublished):
        with pytest.raises(ValueError):
            dto(text=text)


async def test_readiness_shares_probe_and_refreshes_after_expiry(settings):
    from unittest.mock import patch

    from app.infra import kafka

    publisher = KafkaPublisher(settings)
    publisher.ready.set()
    with (
        patch.object(kafka, "AIOKafkaAdminClient", return_value=AsyncMock()) as admin,
        patch.object(kafka, "monotonic", return_value=1) as clock,
    ):
        admin.return_value.list_topics.side_effect = [
            KafkaConnectionError,
            [settings.KAFKA_TOPIC],
        ]
        assert await asyncio.gather(publisher.is_ready(), publisher.is_ready()) == [
            False,
            False,
        ]
        admin.assert_called_once()
        clock.return_value += kafka.READINESS_CACHE_SECONDS
        assert await publisher.is_ready()
        assert admin.call_count == 2
