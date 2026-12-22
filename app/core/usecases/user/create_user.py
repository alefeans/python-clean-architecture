import logging
from dataclasses import dataclass

from app.core.dtos.event import Event
from app.core.dtos.user import CreateUserRequest, UserCreated, UserResponse
from app.core.entities.user import User
from app.core.exceptions import UserAlreadyExistsError
from app.core.ports.crypto import Hasher
from app.core.ports.user import UserUnitOfWork
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID
from app.core.value_objects.password import PasswordHash, PlainPassword

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CreateUserUsecase:
    uow: UserUnitOfWork
    hasher: Hasher

    async def execute(self, dto: CreateUserRequest) -> UserResponse:
        """Creates a new user if the email doesn't already exist.

        Args:
            dto (CreateUserRequest): The data to create the user with.

        Returns:
            UserResponse: The created user.

        Raises:
            InvalidValueError: If the name, email or password is invalid.
            UserAlreadyExistsError: If a user with the same email already exists.
        """
        email, password = Email(dto.email), PlainPassword(dto.password)

        async with self.uow:
            if await self.uow.user_repo.get_by_email(email):
                logger.warning("user_already_exists", extra={"email": email.value})
                raise UserAlreadyExistsError(f"User with email {email.value} already exists")

            user = User(
                id=ID.generate(),
                name=dto.name,
                email=email,
                password=PasswordHash(self.hasher.hash(password.value)),
            )

            await self.uow.user_repo.save(user)
            await self.uow.outbox.enqueue(
                Event(
                    id=ID.generate().value,
                    event_type=UserCreated.EVENT_TYPE,
                    version=UserCreated.VERSION,
                    payload=UserCreated(user_id=str(user.id)),
                )
            )
            return UserResponse(id=str(user.id), name=user.name, email=user.email.value)
