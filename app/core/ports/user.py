from typing import Protocol

from app.core.entities.user import User
from app.core.ports.outbox import OutboxWriter
from app.core.ports.unit_of_work import UnitOfWork
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID


class UserRepo(Protocol):
    """Protocol for user repository operations."""

    async def save(self, user: User) -> None: ...

    async def get_by_id(self, _id: ID) -> User | None: ...

    async def get_by_email(self, email: Email) -> User | None: ...

    async def delete(self, _id: ID) -> bool:
        """Return False when no user has this ID."""
        ...

    async def update(self, user: User) -> User | None:
        """Return None when no user has this ID."""
        ...


class UserUnitOfWork(UnitOfWork, Protocol):
    """Unit of Work protocol for user operations."""

    user_repo: UserRepo
    outbox: OutboxWriter
