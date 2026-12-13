from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.ports.notification import WelcomeNotifier
from app.core.usecases.user.handle_user_created import HandleUserCreatedUsecase


def event(event_type: str = "user.created", version: int = 1) -> Event[UserCreated]:
    return Event(
        id=uuid4(), event_type=event_type, version=version, payload=UserCreated(user_id="42")
    )


async def test_notifies_new_user():
    notifier = Mock(spec_set=WelcomeNotifier)
    assert await HandleUserCreatedUsecase(notifier).execute(event())
    notifier.send.assert_awaited_once_with("42")


@pytest.mark.parametrize(("event_type", "version"), [("other", 1), ("user.created", 2)])
async def test_unsupported_event_is_skipped(event_type, version):
    notifier = Mock(spec_set=WelcomeNotifier)
    assert not await HandleUserCreatedUsecase(notifier).execute(event(event_type, version))
    notifier.send.assert_not_called()
