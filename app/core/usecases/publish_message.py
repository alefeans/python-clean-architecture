from dataclasses import dataclass
from uuid import UUID

from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished
from app.core.ports.event import EventPublisher
from app.core.value_objects.id import ID


@dataclass(frozen=True)
class PublishMessageUsecase:
    publisher: EventPublisher

    async def execute(self, text: str) -> UUID:
        event = Event(
            id=ID.generate().value,
            event_type=MessagePublished.EVENT_TYPE,
            version=MessagePublished.VERSION,
            payload=MessagePublished(text=text),
        )
        await self.publisher.publish(event)
        return event.id
