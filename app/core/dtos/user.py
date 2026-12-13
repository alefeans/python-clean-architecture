from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, kw_only=True)
class CreateUserRequest:
    name: str
    email: str
    password: str


@dataclass(frozen=True, kw_only=True)
class UserResponse:
    id: str
    name: str
    email: str


@dataclass(frozen=True)
class UpdateUser:
    name: str | None = None
    email: str | None = None

    def __post_init__(self):
        if not self.name and not self.email:
            raise ValueError("At least one field must be provided")


@dataclass(frozen=True, kw_only=True)
class UserCreated:
    EVENT_TYPE: ClassVar[str] = "user.created"
    VERSION: ClassVar[int] = 1

    user_id: str
