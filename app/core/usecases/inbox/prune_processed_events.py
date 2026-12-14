from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.ports.inbox import InboxUnitOfWork


@dataclass(frozen=True)
class PruneProcessedEventsUsecase:
    uow: InboxUnitOfWork
    retention: timedelta

    async def execute(self) -> int:
        """Forget events older than the retention, which can no longer be redelivered."""
        async with self.uow:
            return await self.uow.processed.remove_older_than(
                datetime.now(UTC) - self.retention
            )
