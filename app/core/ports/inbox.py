from typing import Protocol
from uuid import UUID

from app.core.ports.unit_of_work import UnitOfWork


class ProcessedEvents(Protocol):
    async def add(self, event_id: UUID) -> bool:
        """Record the event in the caller's transaction. Return False if it was already there."""
        ...


class InboxUnitOfWork(UnitOfWork, Protocol):
    processed: ProcessedEvents
