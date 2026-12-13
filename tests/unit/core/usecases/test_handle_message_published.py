from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished
from app.core.ports.message import MessageRecorder
from app.core.usecases.handle_message_published import HandleMessagePublishedUsecase


async def test_records_message_without_transport_dependencies():
    recorder = Mock(spec_set=MessageRecorder)
    event = Event(
        id=uuid4(),
        event_type="message.published",
        version=1,
        payload=MessagePublished(text="hello\nworld"),
    )
    assert await HandleMessagePublishedUsecase(recorder).execute(event)
    recorder.record.assert_awaited_once_with(event.id, event.payload.text)


@pytest.mark.parametrize(("event_type", "version"), [("other", 1), ("message.published", 2)])
async def test_unsupported_event_is_not_recorded(event_type, version):
    recorder = Mock(spec_set=MessageRecorder)
    event = Event(
        id=uuid4(),
        event_type=event_type,
        version=version,
        payload=MessagePublished(text="hello"),
    )
    assert not await HandleMessagePublishedUsecase(recorder).execute(event)
    recorder.record.assert_not_called()
