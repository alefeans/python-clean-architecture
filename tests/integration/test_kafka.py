import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager, suppress
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.infra import worker


@pytest.fixture(scope="session")
def broker():
    if servers := os.environ.get("TEST_KAFKA_BOOTSTRAP_SERVERS"):
        yield servers
        return

    os.environ.setdefault("TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE", "/var/run/docker.sock")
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
            "KAFKA_TOPIC": f"messages-{uuid4()}",
            "KAFKA_GROUP_ID": f"worker-{uuid4()}",
        }
    )


@pytest.fixture
async def auth(client):
    user = {"name": "Sample", "email": "sample@example.com", "password": "password"}
    response = await client.post("/api/v1/users", json=user)
    assert response.status_code == 201
    response = await client.post(
        "/api/v1/auth/token", data={"username": user["email"], "password": user["password"]}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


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


TEXT = "café\n{}"


async def publish(app, client, auth):
    await app.state.publisher.ready.wait()
    response = await client.post("/api/v1/messages", headers=auth, json={"text": TEXT})
    assert response.status_code == 202
    message_id = str(UUID(response.json()["id"]))
    assert response.json() == {"id": message_id}
    return {"id": message_id, "text": TEXT}


async def test_producer_alone(app, client, auth, reader, settings):
    async with asyncio.timeout(20):
        message = await publish(app, client, auth)
        partition = TopicPartition(settings.KAFKA_TOPIC, 0)
        reader.assign([partition])
        await reader.seek_to_beginning(partition)
        record = await reader.getone()
        assert json.loads(record.value.decode("utf-8")) == {
            "id": message["id"],
            "event_type": "message.published",
            "version": 1,
            "payload": {"text": TEXT},
        }
        assert await reader.end_offsets([partition]) == {partition: 1}


async def test_maximum_escaped_text_fits_in_one_record(app, client, auth):
    async with asyncio.timeout(20):
        await app.state.publisher.ready.wait()
        response = await client.post(
            "/api/v1/messages", headers=auth, json={"text": "\x00" * 100_000}
        )
        assert response.status_code == 202


async def test_invalid_requests(app, client, auth, reader, settings):
    async with asyncio.timeout(20):
        await app.state.publisher.ready.wait()
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = await client.post(
                "/api/v1/messages", headers=headers, json={"text": TEXT}
            )
            assert response.status_code == 401
        for body in (
            {},
            {"text": " \n"},
            {"text": "\x1c"},
            {"text": 1},
            {"text": None},
            {"text": "a" * 100_001},
            {"text": "a" * 1_100_000},
        ):
            response = await client.post("/api/v1/messages", headers=auth, json=body)
            assert response.status_code == 422
            if isinstance(body.get("text"), str):
                assert "input" not in response.json()["detail"][0]
        me = await client.get("/api/v1/auth/me", headers=auth)
        assert (await client.delete(f"/api/v1/users/{me.json()['id']}")).status_code == 204
        response = await client.post("/api/v1/messages", headers=auth, json={"text": TEXT})
        assert response.status_code == 401
        partition = TopicPartition(settings.KAFKA_TOPIC, 0)
        assert await reader.end_offsets([partition]) == {partition: 0}


@asynccontextmanager
async def running_worker(settings):
    with patch.object(worker, "logger", wraps=worker.logger) as logger:
        task = asyncio.create_task(worker.run(settings))
        try:
            yield logger
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


async def wait_for_topic(reader, settings):
    while settings.KAFKA_TOPIC not in await reader.topics():
        await asyncio.sleep(0.1)


async def assert_delivery(reader, settings, logger, message, offset=1):
    partition = TopicPartition(settings.KAFKA_TOPIC, 0)
    while await reader.committed(partition) != offset:
        await asyncio.sleep(0.1)
    logger.info.assert_any_call("message_received", **message)


async def test_consumer_alone_skips_invalid_records(settings, reader):
    message = {"id": str(uuid4()), "text": TEXT}
    topic = settings.KAFKA_TOPIC
    async with asyncio.timeout(30), running_worker(settings) as logger:
        await wait_for_topic(reader, settings)
        producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
        try:
            await producer.start()
            event = {
                "id": message["id"],
                "event_type": "message.published",
                "version": 1,
                "payload": {"text": TEXT},
            }
            invalid = [
                b"{",
                json.dumps(message).encode(),
                json.dumps({**event, "id": "bad"}).encode(),
                json.dumps({**event, "payload": {"text": " "}}).encode(),
                json.dumps({**event, "payload": {"text": "a" * 100_001}}).encode(),
                json.dumps({**event, "event_type": "other"}).encode(),
                json.dumps({**event, "version": 2}).encode(),
                json.dumps({**event, "version": True}).encode(),
                json.dumps({**event, "version": 1.0}).encode(),
            ]
            for record in [*invalid, json.dumps(event).encode()]:
                await producer.send_and_wait(topic, record, partition=0)
            await assert_delivery(reader, settings, logger, message, offset=len(invalid) + 1)
            logger.info.assert_called_once_with("message_received", **message)
            for offset in range(len(invalid)):
                logger.warning.assert_any_call(
                    "invalid_message", topic=topic, partition=0, offset=offset
                )
        finally:
            await producer.stop()


async def test_api_first(app, client, auth, reader, settings):
    async with asyncio.timeout(30):
        message = await publish(app, client, auth)
        async with running_worker(settings) as logger:
            await assert_delivery(reader, settings, logger, message)


@pytest.fixture
async def worker_first(settings, reader):
    async with running_worker(settings) as logger:
        async with asyncio.timeout(20):
            await wait_for_topic(reader, settings)
        yield logger


async def test_worker_first(worker_first, app, client, auth, reader, settings):
    async with asyncio.timeout(30):
        message = await publish(app, client, auth)
        await assert_delivery(reader, settings, worker_first, message)


@pytest.fixture
async def outage(settings):
    # Use a closed bootstrap address without interrupting a shared Compose broker.
    settings.KAFKA_BOOTSTRAP_SERVERS = "127.0.0.1:1"
    async with running_worker(settings) as logger:
        yield logger


async def test_concurrent_recovery(outage, app, client, auth, broker, reader, settings):
    async with asyncio.timeout(30):
        health = await client.get("/health-check/ready")
        assert health.status_code == 503
        assert health.json()["database"] is True
        assert health.json()["kafka"] is False
        assert (await client.get("/api/v1/auth/me", headers=auth)).status_code == 200
        response = await client.post("/api/v1/messages", headers=auth, json={"text": TEXT})
        assert response.status_code == 503
        settings.KAFKA_BOOTSTRAP_SERVERS = broker
        message = await publish(app, client, auth)
        health = await client.get("/health-check/ready")
        assert health.status_code == 200
        assert health.json()["kafka"] is True
        await assert_delivery(reader, settings, outage, message)


@pytest.fixture
def unavailable_broker(settings):
    settings.KAFKA_BOOTSTRAP_SERVERS = "127.0.0.1:1"


async def test_register_offline_then_relay_to_user_topic(
    unavailable_broker, settings, app, client, broker, reader, monkeypatch
):
    from sqlmodel import select

    from app.core.exceptions import PublicationError
    from app.infra import outbox
    from app.infra.db.models.outbox import OutboxEvent

    async def queued():
        async with app.state.sessionmaker() as session:
            return (await session.exec(select(OutboxEvent))).all()

    async with asyncio.timeout(30):
        health = await client.get("/health-check/ready")
        assert health.status_code == 503
        assert health.json()["database"] is True
        assert health.json()["kafka"] is False
        assert (await client.get("/health-check/live")).status_code == 200
        user = {"name": "Ada", "email": "ada@example.com", "password": "sample-pass"}
        response = await client.post("/api/v1/users", json=user)
        assert response.status_code == 201
        [row] = await queued()

        settings.KAFKA_BOOTSTRAP_SERVERS = broker
        settings.KAFKA_USER_TOPIC = f"users-{uuid4()}"
        # Simulate a transient send failure before the first real broker acknowledgement.
        publish = outbox.KafkaPublisher.publish
        attempts = []

        async def fail_once(publisher, event):
            attempts.append(event.id)
            if len(attempts) == 1:
                raise PublicationError
            await publish(publisher, event)

        monkeypatch.setattr(outbox.KafkaPublisher, "publish", fail_once)
        monkeypatch.setattr(outbox, "RETRY_SECONDS", 0.01)
        async with asyncio.TaskGroup() as tasks:
            relay = tasks.create_task(outbox.run(settings))
            while await queued():
                await asyncio.sleep(0.05)
            relay.cancel()

        assert attempts == [row.id, row.id]
        partition = TopicPartition(settings.KAFKA_USER_TOPIC, 0)
        reader.assign([partition])
        await reader.seek_to_beginning(partition)
        record = await reader.getone()
        assert json.loads(record.value) == {
            "id": str(row.id),
            "event_type": "user.created",
            "version": 1,
            "payload": {"user_id": response.json()["id"]},
        }
