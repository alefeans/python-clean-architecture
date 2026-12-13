from app.core.ports.outbox import PendingEvents
from app.infra.db import DBSession
from app.infra.db.repositories.outbox import OutboxRepository
from app.infra.db.unit_of_work.base import BaseUnitOfWork


class OutboxUnitOfWork(BaseUnitOfWork):
    def __init__(self, session: DBSession) -> None:
        super().__init__(session)
        self.outbox: PendingEvents = OutboxRepository(session)
