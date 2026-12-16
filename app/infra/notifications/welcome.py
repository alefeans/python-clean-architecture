from dataclasses import dataclass
from uuid import UUID

from structlog.stdlib import BoundLogger


@dataclass(frozen=True)
class LoggingWelcomeNotifier:
    """Stands in for an email or push provider by logging the notification."""

    logger: BoundLogger

    async def send(self, user_id: str, idempotency_key: UUID) -> None:
        self.logger.info(
            "welcome_notification_sent", user_id=user_id, idempotency_key=str(idempotency_key)
        )
