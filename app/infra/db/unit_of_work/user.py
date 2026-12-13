from app.core.ports import user as ports
from app.core.ports.outbox import OutboxWriter
from app.infra.db import DBSession
from app.infra.db.repositories.outbox import OutboxRepository
from app.infra.db.repositories.user import UserRepo
from app.infra.db.unit_of_work.base import BaseUnitOfWork


class UserUnitOfWork(BaseUnitOfWork):
    def __init__(self, session: DBSession) -> None:
        super().__init__(session)
        self.user_repo: ports.UserRepo = UserRepo(session)
        self.outbox: OutboxWriter = OutboxRepository(session)


def user_uow_factory(session: DBSession) -> UserUnitOfWork:
    return UserUnitOfWork(session)
