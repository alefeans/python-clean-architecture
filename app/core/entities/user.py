from dataclasses import dataclass, replace
from typing import Self

from app.core.exceptions import InvalidUserError, PermissionDeniedError
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID
from app.core.value_objects.password import PasswordHash


@dataclass(frozen=True, kw_only=True)
class User:
    id: ID
    name: str
    email: Email
    password: PasswordHash

    def __post_init__(self):
        if not self.name or not self.name.strip():
            raise InvalidUserError("Name cannot be empty")

    @staticmethod
    def ensure_owned_by(user_id: ID, actor_id: ID) -> None:
        """Static so callers can refuse before a lookup, which keeps a 403 from revealing whether an ID exists."""
        if user_id != actor_id:
            raise PermissionDeniedError("Users can only access their own account")

    def rename(self, name: str) -> Self:
        return replace(self, name=name)

    def change_email(self, email: Email) -> Self:
        return replace(self, email=email)
