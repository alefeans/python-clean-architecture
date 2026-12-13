from dataclasses import dataclass

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.ports.notification import WelcomeNotifier


@dataclass(frozen=True)
class HandleUserCreatedUsecase:
    notifier: WelcomeNotifier

    async def execute(self, event: Event[UserCreated]) -> bool:
        """Return False for unsupported events. Let notification failures propagate."""
        if event.event_type != UserCreated.EVENT_TYPE or event.version != UserCreated.VERSION:
            return False
        await self.notifier.send(event.payload.user_id)
        return True
