from dataclasses import dataclass

from structlog.stdlib import BoundLogger


@dataclass(frozen=True)
class LoggingWelcomeNotifier:
    """Stands in for an email or push provider by logging the notification."""

    logger: BoundLogger

    async def send(self, user_id: str) -> None:
        self.logger.info("welcome_notification_sent", user_id=user_id)
