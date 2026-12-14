import asyncio
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from sqlmodel import select

from app.core.exceptions import PublicationError
from app.core.usecases.outbox import DispatchOutboxEventUsecase
from app.infra.db.models.outbox import OutboxEvent
from app.infra.db.models.user import User
from app.infra.db.unit_of_work.outbox import OutboxUnitOfWork
from app.infra.db.unit_of_work.user import UserUnitOfWork

USER = {"name": "Ada", "email": "ada@example.com", "password": "sample-pass"}


async def dispatch_one(sessions, publisher):
    return await DispatchOutboxEventUsecase(OutboxUnitOfWork(sessions()), publisher).execute()


async def pending(app):
    async with app.state.sessionmaker() as session:
        return (await session.exec(select(OutboxEvent))).all()


async def test_only_creation_enqueues_one_event(client, app):
    response = await client.post("/api/v1/users", json=USER)
    assert response.status_code == 201
    user_id = response.json()["id"]
    assert (await client.post("/api/v1/users", json=USER)).status_code == 409
    token = await client.post(
        "/api/v1/auth/token", data={"username": USER["email"], "password": USER["password"]}
    )
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    assert (
        await client.delete(f"/api/v1/users/{user_id}", headers=headers)
    ).status_code == 204
    [row] = await pending(app)
    assert row.id != UUID(user_id)
    assert (row.event_type, row.version) == ("user.created", 1)
    assert row.payload == {"user_id": user_id}


async def test_rollback_after_flush_leaves_neither_user_nor_event(client, app):
    async def fail_commit(uow):
        await uow.session.flush()
        raise RuntimeError("abort transaction")

    with (
        patch.object(UserUnitOfWork, "commit", fail_commit),
        pytest.raises(RuntimeError, match="abort transaction"),
    ):
        await client.post("/api/v1/users", json=USER)
    async with app.state.sessionmaker() as session:
        assert not (await session.exec(select(User))).all()
    assert not await pending(app)


async def test_failure_keeps_event_until_ack(client, app):
    await client.post("/api/v1/users", json=USER)
    [row] = await pending(app)
    publisher = AsyncMock()
    publisher.publish.side_effect = [PublicationError, None]
    sessions = app.state.sessionmaker
    with pytest.raises(PublicationError):
        await dispatch_one(sessions, publisher)
    assert (await pending(app))[0].id == row.id
    assert await dispatch_one(sessions, publisher)
    assert [call.args[0].id for call in publisher.publish.await_args_list] == [row.id, row.id]
    assert not await pending(app)


async def test_relay_skips_locked_row_and_cancellation_releases_it(client, app):
    await client.post("/api/v1/users", json=USER)
    started = asyncio.Event()

    async def stalled(event):
        started.set()
        await asyncio.Event().wait()

    sessions = app.state.sessionmaker
    first, second = AsyncMock(), AsyncMock()
    first.publish.side_effect = stalled
    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        task = group.create_task(dispatch_one(sessions, first))
        await started.wait()
        assert not await dispatch_one(sessions, second)
        second.publish.assert_not_awaited()
        task.cancel()
    assert await dispatch_one(sessions, second)
    assert first.publish.await_args == second.publish.await_args


async def test_commit_failure_after_ack_releases_lock_for_redelivery(client, app):
    await client.post("/api/v1/users", json=USER)
    sessions = app.state.sessionmaker
    publisher = AsyncMock()
    uow = OutboxUnitOfWork(sessions())
    with (
        patch.object(uow, "commit", side_effect=RuntimeError("commit failed")),
        pytest.raises(RuntimeError, match="commit failed"),
    ):
        await DispatchOutboxEventUsecase(uow, publisher).execute()
    delivered = await dispatch_one(sessions, publisher)
    assert delivered is not None
    assert [attempt.args[0] for attempt in publisher.publish.await_args_list] == [
        delivered
    ] * 2
    assert not await pending(app)
