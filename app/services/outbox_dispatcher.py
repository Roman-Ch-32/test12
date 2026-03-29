import asyncio
import logging

from faststream.rabbit import RabbitBroker
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.settings import settings
from app.messaging import PAYMENTS_NEW_QUEUE
from app.repositories.outbox import OutboxRepository


logger = logging.getLogger(__name__)


class OutboxDispatcher:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        broker: RabbitBroker,
    ) -> None:
        self._session_factory: async_sessionmaker[AsyncSession] = session_factory
        self._broker: RabbitBroker = broker
        self._stop_event: asyncio.Event = asyncio.Event()

    async def dispatch_once(self) -> int:
        published_count: int = 0

        async with self._session_factory() as session:
            repository = OutboxRepository(session)
            outbox_events = await repository.list_unpublished()

            if not outbox_events:
                await session.rollback()
                return 0

            for outbox_event in outbox_events:
                try:
                    await self._broker.publish(
                        outbox_event.payload,
                        queue=PAYMENTS_NEW_QUEUE,
                        exchange=outbox_event.exchange,
                        routing_key=outbox_event.routing_key,
                        persist=True,
                    )
                except Exception as exc:
                    error_message: str = f'Не удалось опубликовать событие: {exc}'
                    repository.mark_failed(outbox_event, error_message)
                    logger.exception(error_message)
                    continue

                repository.mark_published(outbox_event)
                published_count += 1
                logger.info('Событие из outbox опубликовано: %s', outbox_event.id)

            await session.commit()

        return published_count

    async def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.dispatch_once()
            except Exception:
                logger.exception('Ошибка в фоне публикации outbox')
            await asyncio.sleep(settings.outbox_poll_interval_seconds)

    def stop(self) -> None:
        self._stop_event.set()
