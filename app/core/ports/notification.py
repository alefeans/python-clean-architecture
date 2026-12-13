from typing import Protocol


class WelcomeNotifier(Protocol):
    async def send(self, user_id: str) -> None:
        """Notify a new user or raise if the notification fails."""
        ...
