import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from app.infra.api.routers import root


async def test_stalled_dependencies_time_out_together(monkeypatch):
    active = set()
    overlap = asyncio.Event()

    async def stall(name):
        active.add(name)
        if len(active) == 2:
            overlap.set()
        try:
            await asyncio.Event().wait()
        finally:
            active.remove(name)

    monkeypatch.setattr(root, "PROBE_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(root, "database_ready", lambda _: stall("database"))
    request = Mock()
    request.app.state.publisher.is_ready = lambda: stall("kafka")
    async with asyncio.timeout(1):
        response = Mock(headers={})
        health = await root.health_check(request, response, Mock())
    assert overlap.is_set()
    assert not active
    assert response.status_code == 503
    assert not health.database and not health.kafka


async def test_probe_propagates_cancellation():
    check = AsyncMock(side_effect=asyncio.CancelledError)
    with pytest.raises(asyncio.CancelledError):
        await root.probe("kafka", check())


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
