from dataclasses import dataclass

from app.core.dtos.event import Event
from app.core.dtos.message import MessagePublished
from app.core.ports.message import MessageRecorder


@dataclass(frozen=True)
class HandleMessagePublishedUsecase:
    recorder: MessageRecorder

    async def execute(self, event: Event[MessagePublished]) -> bool:
        """Return False for unsupported events. Let recording failures propagate."""
        if (
            event.event_type != MessagePublished.EVENT_TYPE
            or event.version != MessagePublished.VERSION
        ):
            return False
        await self.recorder.record(event.id, event.payload.text)
        return True
