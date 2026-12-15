from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlmodel import select

from app.core.exceptions import EventAlreadyProcessedError
from app.core.usecases.inbox import PruneProcessedEventsUsecase
from app.infra.db.models.inbox import ProcessedEvent
from app.infra.db.unit_of_work.inbox import InboxUnitOfWork


async def test_prune_removes_only_events_past_retention(client, app):
    now = datetime.now(UTC)
    old, recent = uuid4(), uuid4()
    async with app.state.sessionmaker() as session:
        session.add(ProcessedEvent(id=old, processed_at=now - timedelta(days=8)))
        session.add(ProcessedEvent(id=recent, processed_at=now - timedelta(days=6)))
        await session.commit()

    usecase = PruneProcessedEventsUsecase(
        InboxUnitOfWork(app.state.sessionmaker()), timedelta(days=7)
    )
    assert await usecase.execute() == 1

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
