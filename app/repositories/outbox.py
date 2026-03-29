from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import OutboxStatus
from app.models.outbox import OutboxEvent


class OutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    def add(self, outbox_event: OutboxEvent) -> None:
        self._session.add(outbox_event)

    async def list_unpublished(self, limit: int = 100) -> list[OutboxEvent]:
        query: Select[tuple[OutboxEvent]] = (
            select(OutboxEvent)
            .where(OutboxEvent.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED]))
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_by_payment_id(self, payment_id: UUID) -> OutboxEvent | None:
        query: Select[tuple[OutboxEvent]] = select(OutboxEvent).where(
            OutboxEvent.payment_id == payment_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    def mark_published(outbox_event: OutboxEvent) -> None:
        outbox_event.status = OutboxStatus.PUBLISHED
        outbox_event.published_at = datetime.now(UTC)
        outbox_event.error_message = None

    @staticmethod
    def mark_failed(outbox_event: OutboxEvent, error_message: str) -> None:
        outbox_event.status = OutboxStatus.FAILED
        outbox_event.attempts += 1
        outbox_event.error_message = error_message
