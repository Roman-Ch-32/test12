import logging
from datetime import UTC, datetime

from faststream.rabbit import RabbitBroker
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.payment_gateway import PaymentGatewayClient
from app.clients.webhook import WebhookClient
from app.core.settings import settings
from app.messaging import (
    DLX_EXCHANGE,
    PAYMENTS_DLQ_ROUTING_KEY,
    RETRY_EXCHANGE,
    RETRY_ROUTING_KEYS,
)
from app.repositories.payments import PaymentRepository
from app.schemas.payment import PaymentTaskMessage, PaymentWebhookPayload


logger = logging.getLogger(__name__)


class PaymentProcessor:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        broker: RabbitBroker,
        payment_gateway: PaymentGatewayClient,
        webhook_client: WebhookClient,
    ) -> None:
        self._session_factory: async_sessionmaker[AsyncSession] = session_factory
        self._broker: RabbitBroker = broker
        self._payment_gateway: PaymentGatewayClient = payment_gateway
        self._webhook_client: WebhookClient = webhook_client

    async def process(self, message: PaymentTaskMessage) -> None:
        async with self._session_factory() as session:
            payments = PaymentRepository(session)
            payment = await payments.get_by_id_for_update(message.payment_id)

            if payment is None:
                logger.error('Платёж не найден: %s', message.payment_id)
                await session.rollback()
                await self._move_to_dlq(
                    message=message,
                    error_message='Платёж не найден',
                )
                return

            if payment.webhook_delivered_at is not None:
                logger.info('Webhook уже был доставлен, повтор не нужен: %s', payment.id)
                await session.rollback()
                return

            if payment.processed_at is None:
                gateway_result = await self._payment_gateway.process()
                payment.status = gateway_result.status
                payment.processed_at = datetime.now(UTC)
                await session.commit()
                logger.info(
                    'Платёж обработан шлюзом: %s, статус: %s',
                    payment.id,
                    payment.status,
                )
            else:
                await session.rollback()

        async with self._session_factory() as session:
            payments = PaymentRepository(session)
            payment = await payments.get_by_id_for_update(message.payment_id)

            if payment is None:
                logger.error('Платёж пропал перед отправкой webhook: %s', message.payment_id)
                await session.rollback()
                await self._move_to_dlq(
                    message=message,
                    error_message='Платёж не найден перед webhook',
                )
                return

            if payment.webhook_delivered_at is not None:
                logger.info('Webhook уже доставлен другим воркером: %s', payment.id)
                await session.rollback()
                return

            try:
                webhook_payload = PaymentWebhookPayload.from_payment(payment)
                await self._webhook_client.send(
                    webhook_url=payment.webhook_url,
                    payload=webhook_payload,
                )
            except Exception as exc:
                await session.rollback()
                error_message = f'Ошибка отправки webhook: {exc}'
                logger.exception(error_message)
                await self._retry_or_dlq(message=message, error_message=error_message)
                return

            payment.webhook_delivered_at = datetime.now(UTC)
            await session.commit()
            logger.info('Webhook доставлен: %s', payment.id)

    async def _retry_or_dlq(
        self,
        message: PaymentTaskMessage,
        error_message: str,
    ) -> None:
        next_attempt: int = message.attempt + 1
        next_message: PaymentTaskMessage = message.model_copy(
            update={
                'attempt': next_attempt,
                'error_message': error_message,
            },
        )

        if next_attempt > settings.max_processing_attempts:
            await self._move_to_dlq(
                message=next_message,
                error_message=error_message,
            )
            return

        retry_queue: str = RETRY_ROUTING_KEYS[next_attempt]
        await self._broker.publish(
            next_message.model_dump(mode='json'),
            exchange=RETRY_EXCHANGE,
            routing_key=retry_queue,
            persist=True,
        )
        logger.warning(
            'Планируется повторная доставка webhook #%s/%s для платежа %s',
            next_attempt,
            settings.max_processing_attempts,
            message.payment_id,
        )

    async def _move_to_dlq(
        self,
        message: PaymentTaskMessage,
        error_message: str,
    ) -> None:
        dlq_message: PaymentTaskMessage = message.model_copy(
            update={'error_message': error_message},
        )

        await self._broker.publish(
            dlq_message.model_dump(mode='json'),
            exchange=DLX_EXCHANGE,
            routing_key=PAYMENTS_DLQ_ROUTING_KEY,
            persist=True,
        )
        logger.error(
            'Задача доставки webhook отправлена в DLQ для платежа %s после %s неудачных попыток. '
            'Платёж уже обработан, но webhook не доставлен.',
            message.payment_id,
            message.attempt,
        )
