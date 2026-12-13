from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from app.core.dtos.event import Event
from app.core.exceptions import PublicationError
from app.core.ports.event import EventPublisher
from app.core.ports.outbox import OutboxUnitOfWork, PendingEvents
from app.core.usecases.dispatch_outbox_event import DispatchOutboxEventUsecase


@pytest.fixture
def uow():
    class FakeUnitOfWork(OutboxUnitOfWork):
        def __init__(self):
            self.outbox = Mock(spec=PendingEvents)
            self.commit = AsyncMock()
            self.rollback = AsyncMock()

    return FakeUnitOfWork()


async def test_empty_outbox_does_not_publish_or_remove(uow):
    publisher = Mock(spec=EventPublisher)
    uow.outbox.claim_next.return_value = None
    assert await DispatchOutboxEventUsecase(uow, publisher).execute() is None
    publisher.publish.assert_not_called()
    uow.outbox.remove.assert_not_called()


async def test_publish_before_removal_and_commit(uow):
    event = Event(id=uuid4(), event_type="user.created", version=1, payload={"user_id": "u1"})
    uow.outbox.claim_next.return_value = event
    publisher = Mock(spec=EventPublisher)
    calls = Mock()
    calls.attach_mock(publisher.publish, "publish")
    calls.attach_mock(uow.outbox.remove, "remove")
    calls.attach_mock(uow.commit, "commit")
    result = await DispatchOutboxEventUsecase(uow, publisher).execute()
    assert result == event
    assert calls.mock_calls == [call.publish(event), call.remove(event.id), call.commit()]


async def test_publication_failure_rolls_back_without_removal(uow):
    publisher = Mock(spec=EventPublisher)
    publisher.publish.side_effect = PublicationError
    with pytest.raises(PublicationError):
        await DispatchOutboxEventUsecase(uow, publisher).execute()
    uow.outbox.remove.assert_not_called()
    uow.rollback.assert_awaited_once()
    uow.commit.assert_not_called()
