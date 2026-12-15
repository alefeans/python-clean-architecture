from typing import Protocol
from uuid import UUID


class WelcomeNotifier(Protocol):
    async def send(self, user_id: str, idempotency_key: UUID) -> None:
        """Notify a new user once per key, or raise if the notification fails."""
        ...
