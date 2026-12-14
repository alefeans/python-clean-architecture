import asyncio
import signal
from contextlib import suppress
from typing import Final

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings, get_settings
from app.core.exceptions import PublicationError
from app.core.usecases.outbox import DispatchOutboxEventUsecase
from app.infra.db import SessionMaker, create_sessionmaker
from app.infra.db.unit_of_work.outbox import OutboxUnitOfWork
from app.infra.messaging.kafka import KafkaPublisher
from app.logger import configure_logging, setup_logger

logger = setup_logger(__name__)
POLL_SECONDS: Final = 1
RETRY_SECONDS: Final = 5


async def relay(settings: Settings, sessions: SessionMaker) -> None:
    publisher = KafkaPublisher(settings, settings.KAFKA_USER_TOPIC)
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(publisher.run())
        await publisher.ready.wait()
        while True:
            try:
                uow = OutboxUnitOfWork(sessions())
                event = await DispatchOutboxEventUsecase(uow, publisher).execute()
                if event is None:
                    await asyncio.sleep(POLL_SECONDS)
                else:
                    logger.info(
                        "outbox_published", event_id=str(event.id), event_type=event.event_type
                    )
            except (PublicationError, DBAPIError, OSError) as exc:
                logger.warning("outbox_retry", error=type(exc).__name__)
                await asyncio.sleep(RETRY_SECONDS)


async def run(settings: Settings) -> None:
    engine = create_async_engine(str(settings.DB_URL))
    try:
        await relay(settings, create_sessionmaker(engine))
    finally:
        await engine.dispose()


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, json_logs=True)
    task = asyncio.create_task(run(settings))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    with suppress(asyncio.CancelledError):
        await task
    logger.info("outbox_relay_stopped")


if __name__ == "__main__":
    asyncio.run(main())
