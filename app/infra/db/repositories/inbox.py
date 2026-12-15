from datetime import datetime
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, delete

from app.core.exceptions import EventAlreadyProcessedError
from app.infra.db import DBSession
from app.infra.db.models.inbox import ProcessedEvent


class ProcessedEventRepository:
    def __init__(self, session: DBSession) -> None:
        self.session = session

    async def add(self, event_id: UUID) -> None:
        statement = (
            insert(ProcessedEvent)
            .values(id=event_id)
            .on_conflict_do_nothing()
            .returning(col(ProcessedEvent.id))
        )
        if (await self.session.exec(statement)).first() is None:
            raise EventAlreadyProcessedError(f"Event {event_id} was already processed")

    async def remove_older_than(self, cutoff: datetime) -> int:
        statement = delete(ProcessedEvent).where(col(ProcessedEvent.processed_at) < cutoff)
        return (await self.session.exec(statement)).rowcount
