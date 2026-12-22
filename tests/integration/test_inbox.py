from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlmodel import select

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.exceptions import EventAlreadyProcessedError
from app.core.ports.notification import WelcomeNotifier
from app.core.usecases.user.welcome_new_user import WelcomeNewUserUsecase
from app.infra.db.models.inbox import ProcessedEvent
from app.infra.db.unit_of_work.inbox import InboxUnitOfWork
from app.infra.workers.welcome_consumer import prune_processed_events


async def test_prune_removes_only_events_past_retention(client, app):
    now = datetime.now(UTC)
    old, recent = uuid4(), uuid4()
    async with app.state.sessionmaker() as session:
        session.add(ProcessedEvent(id=old, processed_at=now - timedelta(days=8)))
        session.add(ProcessedEvent(id=recent, processed_at=now - timedelta(days=6)))
        await session.commit()

    assert await prune_processed_events(app.state.sessionmaker) == 1

    async with app.state.sessionmaker() as session:
        remaining = (await session.exec(select(ProcessedEvent.id))).all()
    assert remaining == [recent]


async def test_recording_the_same_event_twice_raises(client, app):
    event_id = uuid4()
    async with InboxUnitOfWork(app.state.sessionmaker()) as uow:
        await uow.processed.add(event_id)

    with pytest.raises(EventAlreadyProcessedError):
        async with InboxUnitOfWork(app.state.sessionmaker()) as uow:
            await uow.processed.add(event_id)


async def test_failed_notification_leaves_no_record(client, app):
    created = Event(
        id=uuid4(), event_type="user.created", version=1, payload=UserCreated(user_id="42")
    )
    notifier = Mock(spec_set=WelcomeNotifier)
    notifier.send.side_effect = OSError
    with pytest.raises(OSError):
        await WelcomeNewUserUsecase(
            InboxUnitOfWork(app.state.sessionmaker()), notifier
        ).execute(created)

    async with app.state.sessionmaker() as session:
        assert await session.get(ProcessedEvent, created.id) is None
