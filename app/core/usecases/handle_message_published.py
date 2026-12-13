from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished


@dataclass(frozen=True)
class HandleMessagePublishedUsecase:
    record: Callable[[UUID, str], None]

    def execute(self, event: Event[MessagePublished]) -> bool:
        """Return False for unsupported events. Let recording failures propagate."""
        if (
            event.event_type != MessagePublished.EVENT_TYPE
            or event.version != MessagePublished.VERSION
        ):
            return False
        self.record(event.id, event.payload.text)
        return True
