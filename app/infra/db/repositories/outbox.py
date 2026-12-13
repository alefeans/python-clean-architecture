from dataclasses import asdict
from uuid import UUID

from sqlmodel import col, delete, select

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.infra.db import DBSession
from app.infra.db.models.outbox import OutboxEvent


class OutboxRepository:
    def __init__(self, session: DBSession) -> None:
        self.session = session

    async def enqueue(self, event: Event[UserCreated]) -> None:
        self.session.add(
            OutboxEvent(
                id=event.id,
                event_type=event.event_type,
                version=event.version,
                payload=asdict(event.payload),
            )
        )

    async def claim_next(self) -> Event[dict[str, object]] | None:
        statement = (
            select(OutboxEvent)
            .order_by(col(OutboxEvent.created_at), col(OutboxEvent.id))
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = (await self.session.exec(statement)).first()
        if row is None:
            return None
        return Event(
            id=row.id, event_type=row.event_type, version=row.version, payload=row.payload
        )

    async def remove(self, event_id: UUID) -> None:
        await self.session.exec(delete(OutboxEvent).where(col(OutboxEvent.id) == event_id))
