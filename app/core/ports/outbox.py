from typing import Protocol

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated


class OutboxWriter(Protocol):
    async def enqueue(self, event: Event[UserCreated]) -> None:
        """Stage the event in the caller's transaction."""
        ...
