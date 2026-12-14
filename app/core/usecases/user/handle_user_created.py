from dataclasses import dataclass
from enum import StrEnum

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.ports.inbox import InboxUnitOfWork
from app.core.ports.notification import WelcomeNotifier


class HandleResult(StrEnum):
    SENT = "sent"
    DUPLICATE = "duplicate"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class HandleUserCreatedUsecase:
    uow: InboxUnitOfWork
    notifier: WelcomeNotifier

    async def execute(self, event: Event[UserCreated]) -> HandleResult:
        """Welcome each new user once per event ID. Let notification failures propagate."""
        if event.event_type != UserCreated.EVENT_TYPE or event.version != UserCreated.VERSION:
            return HandleResult.UNSUPPORTED
        # The event ID and the notification share one transaction: a failed send rolls the ID
        # back, so the redelivered event is handled again instead of being skipped.
        async with self.uow:
            if not await self.uow.processed.add(event.id):
                return HandleResult.DUPLICATE
            await self.notifier.send(event.payload.user_id)
        return HandleResult.SENT
