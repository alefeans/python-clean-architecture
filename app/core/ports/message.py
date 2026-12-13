from typing import Protocol

from app.core.dtos.message import Message


class MessagePublisher(Protocol):
    async def publish(self, message: Message) -> None: ...
