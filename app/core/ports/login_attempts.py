from typing import Protocol


class LoginAttempts(Protocol):
    """Tracks failed logins so repeated guessing can be blocked."""

    async def blocked_for(self, key: str) -> int | None:
        """Return the seconds until `key` may try again, or None if it is not blocked."""
        ...

    async def record_failure(self, key: str) -> None:
        """Count a failed login for `key`."""
        ...

    async def reset(self, key: str) -> None:
        """Forget the failures for `key` after a successful login."""
        ...
