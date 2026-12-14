from dataclasses import dataclass

from app.core.exceptions import PermissionDeniedError
from app.core.ports.user import UserUnitOfWork
from app.core.value_objects.id import ID
from app.logger import setup_logger

logger = setup_logger(__name__)


@dataclass(frozen=True)
class DeleteUserUsecase:
    uow: UserUnitOfWork

    async def execute(self, user_id: str, actor_id: str) -> bool:
        """Deletes a user.

        Args:
            user_id: The ID of the user to delete.
            actor_id: The ID of the authenticated user making the request.

        Returns:
            True if the user was deleted, False otherwise.

        Raises:
            InvalidIDError: If the user ID format is invalid.
            PermissionDeniedError: If the actor is not the user.
        """
        id_value = ID.from_string(user_id)
        if id_value != ID.from_string(actor_id):
            raise PermissionDeniedError("Users can only access their own account")

        async with self.uow:
            result = await self.uow.user_repo.delete(id_value)
        if result:
            logger.info("user_deleted", user_id=user_id)
        return result
