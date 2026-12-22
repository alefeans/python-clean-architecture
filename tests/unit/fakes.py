"""In-memory implementations of the core ports.

Passing them to the use cases lets the type checker verify they follow the Protocols."""

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.entities.user import User
from app.core.ports.outbox import OutboxWriter
from app.core.ports.user import UserRepo
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID
from app.core.value_objects.password import PasswordHash


class FakeHasher:
    def hash(self, value: str) -> PasswordHash:
        return PasswordHash(f"hashed:{value}")

    def verify(self, value: str, hashed: PasswordHash) -> bool:
        return hashed == self.hash(value)


class InMemoryUserRepo:
    def __init__(self, users: list[User] | None = None) -> None:
        self.users: dict[ID, User] = {user.id: user for user in users or []}

    async def save(self, user: User) -> None:
        self.users[user.id] = user

    async def get_by_id(self, _id: ID) -> User | None:
        return self.users.get(_id)

    async def get_by_email(self, email: Email) -> User | None:
        return next((user for user in self.users.values() if user.email == email), None)

    async def delete(self, _id: ID) -> bool:
        return self.users.pop(_id, None) is not None

    async def update(self, user: User) -> User | None:
        if user.id not in self.users:
            return None
        self.users[user.id] = user
        return user


class InMemoryOutbox:
    def __init__(self) -> None:
        self.events: list[Event[UserCreated]] = []

    async def enqueue(self, event: Event[UserCreated]) -> None:
        self.events.append(event)


class InMemoryUserUnitOfWork:
    """Applies writes immediately and records how the unit of work ended."""

    def __init__(self, users: list[User] | None = None) -> None:
        self.user_repo: UserRepo = InMemoryUserRepo(users)
        self.outbox: OutboxWriter = InMemoryOutbox()
        self.commits = 0
        self.rollbacks = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is None:
            await self.commit()
        else:
            await self.rollback()

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1
