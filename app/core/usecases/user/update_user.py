import logging
from dataclasses import dataclass

from app.core.dtos.user import UpdateUser, UserResponse
from app.core.entities.user import User
from app.core.exceptions import UserNotFoundError
from app.core.ports.user import UserUnitOfWork
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UpdateUserUsecase:
    uow: UserUnitOfWork

    async def execute(self, user_id: str, actor_id: str, dto: UpdateUser) -> UserResponse:
        """Updates a user.

        Args:
            user_id: The ID of the user to update.
            actor_id: The ID of the authenticated user making the request.
            dto: The data to update the user with.

        Returns:
            UserResponse: The updated user data.

        Raises:
            InvalidIDError: If the user ID format is invalid.
            InvalidEmailError: If the email format is invalid.
            PermissionDeniedError: If the actor is not the user.
            UserNotFoundError: If the user is not found.
        """
        id_value = ID.from_string(user_id)
        User.ensure_owned_by(id_value, ID.from_string(actor_id))

        async with self.uow:
            user = await self.uow.user_repo.get_by_id(id_value)
            if not user:
                raise UserNotFoundError(f"User with ID {user_id} not found")

            if dto.name:
                user = user.rename(dto.name)
            if dto.email:
                user = user.change_email(Email(dto.email))

            updated_user = await self.uow.user_repo.update(user)
            if not updated_user:
                raise UserNotFoundError(f"User with ID {user_id} not found")

            logger.info("user_updated", extra={"user_id": user_id})
            return UserResponse(
                id=str(updated_user.id),
                name=updated_user.name,
                email=updated_user.email.value,
            )
