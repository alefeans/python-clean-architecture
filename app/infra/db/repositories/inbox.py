from datetime import datetime
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, delete

from app.infra.db import DBSession
from app.infra.db.models.inbox import ProcessedEvent


class ProcessedEventRepository:
    def __init__(self, session: DBSession) -> None:
        self.session = session

    async def add(self, event_id: UUID) -> bool:
        statement = (
            insert(ProcessedEvent)
            .values(id=event_id)
            .on_conflict_do_nothing()
            .returning(col(ProcessedEvent.id))
        )
        return (await self.session.exec(statement)).first() is not None

    async def remove_older_than(self, cutoff: datetime) -> int:
        statement = delete(ProcessedEvent).where(col(ProcessedEvent.processed_at) < cutoff)
        return (await self.session.exec(statement)).rowcount
