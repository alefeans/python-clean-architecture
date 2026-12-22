import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager, suppress
from unittest.mock import patch
from uuid import uuid4

import pytest
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition
from sqlmodel import select
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.infra.db.models.outbox import OutboxEvent
from app.infra.messaging import kafka
from app.infra.messaging.kafka import PublicationError
from app.infra.workers import outbox_relay, welcome_consumer


@pytest.fixture(scope="session")
def broker(request):
    if servers := os.environ.get("TEST_KAFKA_BOOTSTRAP_SERVERS"):
        yield servers
        return

    request.getfixturevalue("containers")
    # Kafka advertises its host port to clients, so choose it before starting the broker.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    servers = f"127.0.0.1:{port}"
    with (
        DockerImage("docker/kafka") as image,
        DockerContainer(str(image))
        .with_bind_ports(9092, port)
        .with_envs(
            KAFKA_NODE_ID="1",
            KAFKA_PROCESS_ROLES="broker,controller",
            KAFKA_CONTROLLER_QUORUM_VOTERS="1@localhost:9093",
            KAFKA_CONTROLLER_LISTENER_NAMES="CONTROLLER",
            KAFKA_LISTENERS="PLAINTEXT://:9092,CONTROLLER://:9093",
            KAFKA_ADVERTISED_LISTENERS=f"PLAINTEXT://{servers}",
            KAFKA_LISTENER_SECURITY_PROTOCOL_MAP="CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT",
            KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR="1",
            KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS="0",
            KAFKA_AUTO_CREATE_TOPICS_ENABLE="false",
        )
        .waiting_for(LogMessageWaitStrategy("Kafka Server started")),
    ):
        yield servers


@pytest.fixture
def settings(settings, broker):
    return settings.model_copy(
        update={
            "KAFKA_BOOTSTRAP_SERVERS": broker,
            "KAFKA_USER_TOPIC": f"users-{uuid4()}",
            "KAFKA_GROUP_ID": f"welcome-{uuid4()}",
        }
    )


@pytest.fixture
async def reader(settings, broker):
    consumer = AIOKafkaConsumer(
        bootstrap_servers=broker, group_id=settings.KAFKA_GROUP_ID, enable_auto_commit=False
    )
    try:
        async with asyncio.timeout(20):
            await consumer.start()
        yield consumer
    finally:
        await consumer.stop()


@asynccontextmanager
async def running(worker, settings):
    with patch.object(worker, "logger", wraps=worker.logger) as logger:
        task = asyncio.create_task(worker.run(settings))
        try:
            yield logger
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


async def wait_for_topic(reader, settings):
    while settings.KAFKA_USER_TOPIC not in await reader.topics():
        await asyncio.sleep(0.1)


async def wait_for_commit(reader, settings, offset):
    partition = TopicPartition(settings.KAFKA_USER_TOPIC, 0)
    while await reader.committed(partition) != offset:
        await asyncio.sleep(0.1)


def event(user_id: str) -> dict:
    return {
        "id": str(uuid4()),
        "event_type": "user.created",
        "version": 1,
        "payload": {"user_id": user_id},
    }


async def test_consumer_skips_invalid_records(settings, reader):
    valid = event("42")
    invalid = [
        b"{",
        json.dumps(valid["payload"]).encode(),
        json.dumps({**valid, "id": "bad"}).encode(),
        json.dumps({**valid, "payload": {"user_id": 42}}).encode(),
        json.dumps({**valid, "event_type": "other"}).encode(),
        json.dumps({**valid, "version": 2}).encode(),
        json.dumps({**valid, "version": True}).encode(),
    ]
    async with asyncio.timeout(30), running(welcome_consumer, settings) as logger:
        await wait_for_topic(reader, settings)
        producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
        try:
            await producer.start()
            for record in [*invalid, json.dumps(valid).encode()]:
                await producer.send_and_wait(settings.KAFKA_USER_TOPIC, record, partition=0)
        finally:
            await producer.stop()
        await wait_for_commit(reader, settings, len(invalid) + 1)
    logger.info.assert_called_once_with(
        "welcome_notification_sent", user_id="42", idempotency_key=valid["id"]
    )
    for offset in range(len(invalid)):
        logger.warning.assert_any_call(
            "invalid_event", topic=settings.KAFKA_USER_TOPIC, partition=0, offset=offset
        )


async def test_consumer_sends_one_welcome_per_event(settings, reader):
    duplicated = json.dumps(event("42")).encode()
    async with asyncio.timeout(30), running(welcome_consumer, settings) as logger:
        await wait_for_topic(reader, settings)
        producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
        try:
            await producer.start()
            # A redelivery, e.g. the relay crashed after the ack but before deleting the row.
            for _ in range(2):
                await producer.send_and_wait(
                    settings.KAFKA_USER_TOPIC, duplicated, partition=0
                )
        finally:
            await producer.stop()
        await wait_for_commit(reader, settings, 2)
    event_id = json.loads(duplicated)["id"]
    logger.info.assert_any_call(
        "welcome_notification_sent", user_id="42", idempotency_key=event_id
    )
    logger.info.assert_called_with("duplicate_event_skipped", event_id=event_id)
    assert logger.info.call_count == 2


async def test_registration_reaches_consumer_after_broker_outage(
    settings, app, client, broker, reader, monkeypatch
):
    async def queued():
        async with app.state.sessionmaker() as session:
            return (await session.exec(select(OutboxEvent))).all()

    async with asyncio.timeout(60):
        # The API only writes to PostgreSQL. No relay is running yet, so events wait in the outbox.
        assert (await client.get("/health-check/ready")).status_code == 200
        user = {"name": "Ada", "email": "ada@example.com", "password": "sample-pass"}
        response = await client.post("/api/v1/users", json=user)
        assert response.status_code == 201
        user_id = response.json()["id"]
        [row] = await queued()

        # Simulate a transient send failure before the first real broker acknowledgement.
        publish = outbox_relay.KafkaPublisher.publish
        attempts = []

        async def fail_once(publisher, event):
            attempts.append(event.id)
            if len(attempts) == 1:
                raise PublicationError
            await publish(publisher, event)

        monkeypatch.setattr(outbox_relay.KafkaPublisher, "publish", fail_once)
        monkeypatch.setattr(outbox_relay, "RETRY_SECONDS", 0.01)
        async with (
            running(outbox_relay, settings),
            running(welcome_consumer, settings) as consumer_logger,
        ):
            while await queued():
                await asyncio.sleep(0.05)
            await wait_for_commit(reader, settings, 1)

    assert attempts == [row.id, row.id]
    consumer_logger.info.assert_called_once_with(
        "welcome_notification_sent", user_id=user_id, idempotency_key=str(row.id)
    )
    partition = TopicPartition(settings.KAFKA_USER_TOPIC, 0)
    reader.assign([partition])
    await reader.seek_to_beginning(partition)
    record = await reader.getone()
    assert json.loads(record.value) == {
        "id": str(row.id),
        "event_type": "user.created",
        "version": 1,
        "payload": {"user_id": user_id},
    }


async def test_consumer_recovers_after_broker_outage(settings, broker, reader):
    valid = event("42")
    async with asyncio.timeout(30):
        settings.KAFKA_BOOTSTRAP_SERVERS = "127.0.0.1:1"
        with patch.object(kafka, "logger", wraps=kafka.logger) as kafka_logger:
            async with running(welcome_consumer, settings) as logger:
                while not kafka_logger.warning.called:
                    await asyncio.sleep(0.05)
                settings.KAFKA_BOOTSTRAP_SERVERS = broker
                await wait_for_topic(reader, settings)
                producer = AIOKafkaProducer(bootstrap_servers=broker)
                try:
                    await producer.start()
                    await producer.send_and_wait(
                        settings.KAFKA_USER_TOPIC, json.dumps(valid).encode(), partition=0
                    )
                finally:
                    await producer.stop()
                await wait_for_commit(reader, settings, 1)
    logger.info.assert_called_once_with(
        "welcome_notification_sent", user_id="42", idempotency_key=valid["id"]
    )
