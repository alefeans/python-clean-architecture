from app.core.ports.inbox import ProcessedEvents
from app.infra.db import DBSession
from app.infra.db.repositories.inbox import ProcessedEventRepository
from app.infra.db.unit_of_work.base import BaseUnitOfWork


class InboxUnitOfWork(BaseUnitOfWork):
    def __init__(self, session: DBSession) -> None:
        super().__init__(session)
        self.processed: ProcessedEvents = ProcessedEventRepository(session)
