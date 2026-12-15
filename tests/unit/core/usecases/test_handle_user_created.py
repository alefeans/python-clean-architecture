from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.exceptions import EventAlreadyProcessedError
from app.core.ports.notification import WelcomeNotifier
from app.core.ports.unit_of_work import UnitOfWork
from app.core.usecases.user.handle_user_created import HandleResult, HandleUserCreatedUsecase


class FakeInbox(UnitOfWork):
    def __init__(self, seen: bool = False) -> None:
        duplicate = EventAlreadyProcessedError if seen else None
        self.processed = Mock(add=AsyncMock(side_effect=duplicate))
        self.commit = AsyncMock()
        self.rollback = AsyncMock()


def event(event_type: str = "user.created", version: int = 1) -> Event[UserCreated]:
    return Event(
        id=uuid4(), event_type=event_type, version=version, payload=UserCreated(user_id="42")
    )


async def test_notifies_new_user_and_records_event():
    inbox, notifier, created = FakeInbox(), Mock(spec_set=WelcomeNotifier), event()
    assert (
        await HandleUserCreatedUsecase(inbox, notifier).execute(created) == HandleResult.SENT
    )
    inbox.processed.add.assert_awaited_once_with(created.id)
    notifier.send.assert_awaited_once_with("42", idempotency_key=created.id)
    inbox.commit.assert_awaited_once()


async def test_duplicate_event_is_skipped():
    inbox, notifier = FakeInbox(seen=True), Mock(spec_set=WelcomeNotifier)
    result = await HandleUserCreatedUsecase(inbox, notifier).execute(event())
    assert result == HandleResult.DUPLICATE
    notifier.send.assert_not_called()


async def test_failed_notification_rolls_back_the_record():
    inbox, notifier = FakeInbox(), Mock(spec_set=WelcomeNotifier)
    notifier.send.side_effect = OSError
    with pytest.raises(OSError):
        await HandleUserCreatedUsecase(inbox, notifier).execute(event())
    inbox.rollback.assert_awaited_once()
    inbox.commit.assert_not_called()


@pytest.mark.parametrize(("event_type", "version"), [("other", 1), ("user.created", 2)])
async def test_unsupported_event_is_skipped(event_type, version):
    inbox, notifier = FakeInbox(), Mock(spec_set=WelcomeNotifier)
    result = await HandleUserCreatedUsecase(inbox, notifier).execute(
        event(event_type, version)
    )
    assert result == HandleResult.UNSUPPORTED
    notifier.send.assert_not_called()
    inbox.processed.add.assert_not_called()
