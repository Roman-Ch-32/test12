import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.messaging import PAYMENTS_EXCHANGE, PAYMENTS_NEW_ROUTING_KEY
from app.models.enums import PaymentStatus
from app.models.outbox import OutboxEvent
from app.models.payment import Payment
from app.repositories.outbox import OutboxRepository
from app.repositories.payments import PaymentRepository
from app.schemas.payment import PaymentCreateRequest, PaymentDetailResponse, PaymentTaskMessage


logger = logging.getLogger(__name__)


class PaymentService:
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session
        self._payments = PaymentRepository(session)
        self._outbox = OutboxRepository(session)

    async def create_payment(
        self,
        payload: PaymentCreateRequest,
        idempotency_key: str,
    ) -> Payment:
        existing_payment: Payment | None = await self._payments.get_by_idempotency_key(idempotency_key)
        if existing_payment is not None:
            logger.info('Платёж по idempotency key уже существует: %s', idempotency_key)
            return existing_payment

        payment_id: uuid.UUID = uuid.uuid4()

        payment: Payment = Payment(
            id=payment_id,
            amount=payload.amount,
            currency=payload.currency,
            description=payload.description,
            payload_metadata=payload.metadata,
            status=PaymentStatus.PENDING,
            idempotency_key=idempotency_key,
            webhook_url=str(payload.webhook_url),
        )

        self._payments.add(payment)

        try:
            # Принудительно отправляем INSERT в payments внутри текущей транзакции,
            # но без commit. Транзакция всё ещё атомарная.
            await self._session.flush()

            message: PaymentTaskMessage = PaymentTaskMessage(payment_id=payment_id)
            outbox_event: OutboxEvent = OutboxEvent(
                id=uuid.uuid4(),
                payment_id=payment_id,
                event_type='payment.created',
                exchange=PAYMENTS_EXCHANGE.name,
                routing_key=PAYMENTS_NEW_ROUTING_KEY,
                payload=message.model_dump(mode='json'),
            )

            self._outbox.add(outbox_event)
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            existing_payment = await self._payments.get_by_idempotency_key(idempotency_key)
            if existing_payment is None:
                raise

            logger.info(
                'Поймали гонку по идемпотентности, возвращаю существующий платёж: %s',
                idempotency_key,
            )
            return existing_payment

        await self._session.refresh(payment)
        logger.info('Платёж создан: %s', payment.id)
        return payment

    async def get_payment(self, payment_id: uuid.UUID) -> PaymentDetailResponse:
        payment: Payment | None = await self._payments.get_by_id(payment_id)
        if payment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Платёж не найден',
            )

        return PaymentDetailResponse.from_payment(payment)
