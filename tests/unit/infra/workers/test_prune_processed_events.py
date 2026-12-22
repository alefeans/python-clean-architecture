from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.infra.messaging.kafka import TOPIC_RETENTION
from app.infra.workers import welcome_consumer


async def test_removes_events_older_than_topic_retention():
    session = MagicMock()
    sessions = MagicMock()
    sessions.return_value.__aenter__.return_value = session
    before = datetime.now(UTC)

    with patch.object(welcome_consumer, "ProcessedEventRepository") as repository:
        repository.return_value.remove_older_than = AsyncMock(return_value=3)
        assert await welcome_consumer.prune_processed_events(sessions) == 3

    [cutoff] = repository.return_value.remove_older_than.await_args.args
    assert before - TOPIC_RETENTION <= cutoff <= datetime.now(UTC) - TOPIC_RETENTION
    session.begin.return_value.__aexit__.assert_awaited_once_with(None, None, None)
