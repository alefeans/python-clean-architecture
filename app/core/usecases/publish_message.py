from dataclasses import dataclass
from uuid import UUID

from app.core.dtos.message import Message
from app.core.ports.message import MessagePublisher
from app.core.value_objects.id import ID


@dataclass(frozen=True)
class PublishMessageUsecase:
    publisher: MessagePublisher

    async def execute(self, text: str) -> UUID:
        message = Message(id=ID.generate().value, text=text)
        await self.publisher.publish(message)
        return message.id
