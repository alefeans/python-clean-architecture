from dataclasses import dataclass
from enum import StrEnum

from app.core.dtos.event import Event
from app.core.dtos.user import UserCreated
from app.core.exceptions import EventAlreadyProcessedError
from app.core.ports.inbox import InboxUnitOfWork
from app.core.ports.notification import WelcomeNotifier


class WelcomeResult(StrEnum):
    SENT = "sent"
    DUPLICATE = "duplicate"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class WelcomeNewUserUsecase:
    uow: InboxUnitOfWork
    notifier: WelcomeNotifier

    async def execute(self, event: Event[UserCreated]) -> WelcomeResult:
        """Welcome each new user once per event ID. Let notification failures propagate."""
        if event.event_type != UserCreated.EVENT_TYPE or event.version != UserCreated.VERSION:
            return WelcomeResult.UNSUPPORTED
        async with self.uow:
            try:
                await self.uow.processed.add(event.id)
            except EventAlreadyProcessedError:
                return WelcomeResult.DUPLICATE
            await self.notifier.send(event.payload.user_id, idempotency_key=event.id)
        return WelcomeResult.SENT
