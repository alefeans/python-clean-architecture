from dataclasses import dataclass

from app.core.exceptions import InvalidValueError


class InvalidPasswordError(InvalidValueError):
    pass


@dataclass(frozen=True)
class PlainPassword:
    """A password as the user typed it, validated by length."""

    value: str
    _MIN_PASSWORD_LENGTH = 8
    _MAX_PASSWORD_LENGTH = 100

    def __post_init__(self):
        if not (self._MIN_PASSWORD_LENGTH <= len(self.value) <= self._MAX_PASSWORD_LENGTH):
            raise InvalidPasswordError(
                f"Password size must be between {self._MIN_PASSWORD_LENGTH} and {self._MAX_PASSWORD_LENGTH} characters"
            )


@dataclass(frozen=True)
class PasswordHash:
    """A hash from a Hasher or from storage. Length depends on the algorithm, so only an empty value is rejected."""

    value: str

    def __post_init__(self):
        if not self.value:
            raise InvalidPasswordError("Password hash cannot be empty")
