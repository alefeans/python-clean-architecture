from typing import Protocol
from uuid import UUID

from app.core.ports.unit_of_work import UnitOfWork


class ProcessedEvents(Protocol):
    async def add(self, event_id: UUID) -> None:
        """Record the event in the caller's transaction.

        Raises:
            EventAlreadyProcessedError: If the event was already recorded.
        """
        ...


class InboxUnitOfWork(UnitOfWork, Protocol):
    processed: ProcessedEvents
