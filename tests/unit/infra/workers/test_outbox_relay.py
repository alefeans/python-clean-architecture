from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from app.core.dtos.event import Event
from app.infra.db.repositories.outbox import OutboxRepository
from app.infra.db.unit_of_work.outbox import OutboxUnitOfWork
from app.infra.messaging.kafka import KafkaPublisher, PublicationError
from app.infra.workers.outbox_relay import dispatch_next


@pytest.fixture
def uow():
    uow = OutboxUnitOfWork(Mock())
    uow.outbox = Mock(spec=OutboxRepository)
    uow.commit = AsyncMock()
    uow.rollback = AsyncMock()
    uow.session.close = AsyncMock()
    return uow


async def test_empty_outbox_does_not_publish_or_remove(uow):
    publisher = Mock(spec=KafkaPublisher)
    uow.outbox.claim_next.return_value = None
    assert await dispatch_next(uow, publisher) is None
    publisher.publish.assert_not_called()
    uow.outbox.remove.assert_not_called()


async def test_publish_before_removal_and_commit(uow):
    event = Event(id=uuid4(), event_type="user.created", version=1, payload={"user_id": "u1"})
    uow.outbox.claim_next.return_value = event
    publisher = Mock(spec=KafkaPublisher)
    calls = Mock()
    calls.attach_mock(publisher.publish, "publish")
    calls.attach_mock(uow.outbox.remove, "remove")
    calls.attach_mock(uow.commit, "commit")
    assert await dispatch_next(uow, publisher) == event
    assert calls.mock_calls == [call.publish(event), call.remove(event.id), call.commit()]


async def test_publication_failure_rolls_back_without_removal(uow):
    publisher = Mock(spec=KafkaPublisher)
    publisher.publish.side_effect = PublicationError
    with pytest.raises(PublicationError):
        await dispatch_next(uow, publisher)
    uow.outbox.remove.assert_not_called()
    uow.rollback.assert_awaited_once()
    uow.commit.assert_not_called()
