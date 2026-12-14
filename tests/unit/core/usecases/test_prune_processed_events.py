from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from app.core.ports.unit_of_work import UnitOfWork
from app.core.usecases.inbox import PruneProcessedEventsUsecase


class FakeInbox(UnitOfWork):
    def __init__(self) -> None:
        self.processed = Mock(remove_older_than=AsyncMock(return_value=3))
        self.commit = AsyncMock()
        self.rollback = AsyncMock()


async def test_removes_events_older_than_retention():
    inbox = FakeInbox()
    before = datetime.now(UTC)

    removed = await PruneProcessedEventsUsecase(inbox, timedelta(days=7)).execute()

    assert removed == 3
    [cutoff] = inbox.processed.remove_older_than.await_args.args
    assert before - timedelta(days=7) <= cutoff <= datetime.now(UTC) - timedelta(days=7)
    inbox.commit.assert_awaited_once()
