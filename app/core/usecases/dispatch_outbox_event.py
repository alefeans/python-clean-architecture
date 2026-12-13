from dataclasses import dataclass

from app.core.dtos.event import Event
from app.core.ports.event import EventPublisher
from app.core.ports.outbox import OutboxUnitOfWork


@dataclass(frozen=True)
class DispatchOutboxEventUsecase:
    uow: OutboxUnitOfWork
    publisher: EventPublisher

    async def execute(self) -> Event[dict[str, object]] | None:
        """Return the dispatched event after commit, or None when no work is available."""
        async with self.uow:
            event = await self.uow.outbox.claim_next()
            if event is None:
                return None

            await self.publisher.publish(event)
            await self.uow.outbox.remove(event.id)
        return event
