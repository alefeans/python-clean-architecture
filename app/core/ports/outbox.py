from typing import Protocol
from uuid import UUID

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.ports.unit_of_work import UnitOfWork


class OutboxWriter(Protocol):
    async def enqueue(self, event: Event[UserCreated]) -> None:
        """Stage the event in the caller's transaction."""
        ...


class PendingEvents(Protocol):
    async def claim_next(self) -> Event[dict[str, object]] | None:
        """Reserve one pending event until the transaction ends."""
        ...

    async def remove(self, event_id: UUID) -> None: ...


class OutboxUnitOfWork(UnitOfWork, Protocol):
    outbox: PendingEvents
