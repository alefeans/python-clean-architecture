from pwdlib import PasswordHash as PwdlibPasswordHash

from app.core.value_objects.password import PasswordHash


class Hasher:
    def __init__(self) -> None:
        self.context = PwdlibPasswordHash.recommended()

    def hash(self, value: str) -> PasswordHash:
        return PasswordHash(self.context.hash(value))

    def verify(self, value: str, hashed: PasswordHash) -> bool:
        return self.context.verify(value, hashed.value)
