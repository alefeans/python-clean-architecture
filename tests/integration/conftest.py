import os
from collections.abc import AsyncGenerator, Iterator

import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlmodel import SQLModel
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer
from testcontainers.core.container import Reaper

from app.config import Settings, get_settings
from app.infra.api.app import create_app


@pytest.fixture(scope="session")
def containers() -> None:
    """Start the Ryuk reaper that removes test containers, even after a crash."""
    # Docker Desktop cannot mount its host-side socket path into Ryuk; the VM path works everywhere
    os.environ.setdefault("TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE", "/var/run/docker.sock")
    # Docker Desktop can report Ryuk as running before it publishes its port, and Testcontainers
    # reads the port only once. Start Ryuk again until the port is ready.
    for attempt in range(5):
        try:
            Reaper.get_instance()
            return
        except ConnectionError:
            Reaper.delete_instance()
            if attempt == 4:
                raise


@pytest.fixture(scope="session")
def db_url(request: pytest.FixtureRequest) -> Iterator[str]:
    # Opt-in reuse of an existing database (e.g. `docker compose run tests`). Its data is wiped,
    # so this deliberately ignores DB_URL, which may point at a dev database.
    if url := os.environ.get("TEST_DB_URL"):
        yield url
        return
    request.getfixturevalue("containers")
    with PostgresContainer("postgres:19.0-alpine", driver="asyncpg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def redis_url(request: pytest.FixtureRequest) -> Iterator[str]:
    # Opt-in reuse of an existing Redis. Tests flush its current database.
    if url := os.environ.get("TEST_REDIS_URL"):
        yield url
        return
    request.getfixturevalue("containers")
    with RedisContainer("redis:8.2.13-alpine") as redis:
        yield f"redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(6379)}/0"


@pytest.fixture(scope="session")
def alembic_config(db_url: str) -> Config:
    os.environ["DB_URL"] = db_url
    get_settings.cache_clear()
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def settings(alembic_config: Config, redis_url: str) -> Iterator[Settings]:
    command.upgrade(alembic_config, "head")
    yield get_settings().model_copy(update={"REDIS_URL": redis_url})
    command.downgrade(alembic_config, "base")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient]:
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client
        async with app.state.sessionmaker() as session:
            for table in reversed(SQLModel.metadata.sorted_tables):
                await session.exec(table.delete())
            await session.commit()
        await app.state.redis.flushdb()
