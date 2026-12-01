from pwdlib import PasswordHash


class Hasher:
    def __init__(self) -> None:
        self.context = PasswordHash.recommended()

    def hash(self, value: str) -> str:
        return self.context.hash(value)

    def verify(self, value: str, hashed: str) -> bool:
        return self.context.verify(value, hashed)
