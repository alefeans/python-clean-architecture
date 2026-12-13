from typing import Protocol

from app.core.dtos.event import Event


class EventPublisher(Protocol):
    async def publish[T](self, event: Event[T]) -> None: ...
