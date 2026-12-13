from dataclasses import asdict

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.ports import user as ports
from app.infra.db import DBSession
from app.infra.db.models.outbox import OutboxEvent
from app.infra.db.repositories.user import UserRepo
from app.infra.db.unit_of_work.base import BaseUnitOfWork


class UserUnitOfWork(BaseUnitOfWork):
    def __init__(self, session: DBSession) -> None:
        super().__init__(session)
        self.user_repo: ports.UserRepo = UserRepo(session)

    def enqueue(self, event: Event[UserCreated]) -> None:
        self.session.add(
            OutboxEvent(
                id=event.id,
                event_type=event.event_type,
                version=event.version,
                payload=asdict(event.payload),
            )
        )


def user_uow_factory(session: DBSession) -> UserUnitOfWork:
    return UserUnitOfWork(session)
