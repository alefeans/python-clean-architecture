import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from app.infra.api.routers import root


async def test_stalled_database_times_out(monkeypatch):
    async def stall(_):
        await asyncio.Event().wait()
        return True

    monkeypatch.setattr(root, "PROBE_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(root, "database_ready", stall)
    async with asyncio.timeout(1):
        response = Mock(headers={})
        health = await root.readiness(Mock(), response, Mock())
    assert response.status_code == 503
    assert health.status == "unhealthy"
    assert not health.database


async def test_probe_propagates_cancellation():
    check = AsyncMock(side_effect=asyncio.CancelledError)
    with pytest.raises(asyncio.CancelledError):
        await root.probe("database", check())


async def test_slow_cleanup_does_not_delay_timeout(monkeypatch):
    release = asyncio.Event()
    cleaned = asyncio.Event()

    async def stalled_query():
        try:
            await asyncio.Event().wait()
        finally:
            await release.wait()
            cleaned.set()

    monkeypatch.setattr(root, "PROBE_TIMEOUT_SECONDS", 0.05)
    try:
        async with asyncio.timeout(1):
            assert not await root.probe("database", stalled_query())
    finally:
        release.set()
    async with asyncio.timeout(1):
        await cleaned.wait()
