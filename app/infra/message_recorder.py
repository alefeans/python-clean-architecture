from dataclasses import dataclass
from uuid import UUID

from structlog.stdlib import BoundLogger


@dataclass(frozen=True)
class LoggingMessageRecorder:
    logger: BoundLogger

    async def record(self, message_id: UUID, text: str) -> None:
        self.logger.info("message_received", id=str(message_id), text=text)
