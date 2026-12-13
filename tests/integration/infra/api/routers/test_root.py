from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.infra.api.dependencies.database import get_sessionmaker
from app.infra.db import create_sessionmaker


async def test_health_check(app, client):
    response = await client.get("/health-check/ready")
    assert response.status_code == 200
    assert response.json() == {
        "title": app.state.settings.APP_TITLE,
        "description": app.state.settings.APP_DESCRIPTION,
        "version": app.state.settings.APP_VERSION,
        "status": "healthy",
        "database": True,
    }


async def test_database_outage(app, client, monkeypatch):
    engine = create_async_engine("postgresql+asyncpg://127.0.0.1:1/test")
    try:
        with monkeypatch.context() as patch:
            patch.setitem(
                app.dependency_overrides, get_sessionmaker, lambda: create_sessionmaker(engine)
            )
            response = await client.get("/health-check/ready")
            assert response.status_code == 503
            assert response.json()["status"] == "unhealthy"
            assert response.json()["database"] is False
            assert "127.0.0.1" not in response.text
    finally:
        await engine.dispose()


async def test_liveness_without_lifespan(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health-check/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}
