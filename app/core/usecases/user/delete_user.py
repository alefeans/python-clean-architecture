import logging
from dataclasses import dataclass

from app.core.entities.user import User
from app.core.ports.user import UserUnitOfWork
from app.core.value_objects.id import ID

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeleteUserUsecase:
    uow: UserUnitOfWork

    async def execute(self, user_id: str, actor_id: str) -> bool:
        """Deletes a user.

        Returns:
            True if the user was deleted, False otherwise.

        Raises:
            InvalidIDError: If an ID format is invalid.
            PermissionDeniedError: If the actor is not the user.
        """
        id_value = ID.from_string(user_id)
        User.ensure_owned_by(id_value, ID.from_string(actor_id))

        async with self.uow:
            result = await self.uow.user_repo.delete(id_value)
        if result:
            logger.info("user_deleted user_id=%s", user_id)
        return result
