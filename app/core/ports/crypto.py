from typing import Protocol

from app.core.value_objects.password import PasswordHash


class Hasher(Protocol):
    def hash(self, value: str) -> PasswordHash: ...

    def verify(self, value: str, hashed: PasswordHash) -> bool: ...
