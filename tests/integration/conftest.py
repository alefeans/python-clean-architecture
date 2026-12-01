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

from app.config import Settings, get_settings
from app.infra.api.app import create_app


@pytest.fixture(scope="session")
def db_url() -> Iterator[str]:
    # Opt-in reuse of an existing database (e.g. `docker compose run tests`). Its data is wiped,
    # so this deliberately ignores DB_URL, which may point at a dev database.
    if url := os.environ.get("TEST_DB_URL"):
        yield url
        return
    # Docker Desktop cannot mount its host-side socket path into Ryuk; the VM path works everywhere
    os.environ.setdefault("TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE", "/var/run/docker.sock")
    with PostgresContainer("postgres:18.7-alpine", driver="asyncpg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def alembic_config(db_url: str) -> Config:
    os.environ["DB_URL"] = db_url
    get_settings.cache_clear()
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def settings(alembic_config: Config) -> Iterator[Settings]:
    command.upgrade(alembic_config, "head")
    yield get_settings()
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
