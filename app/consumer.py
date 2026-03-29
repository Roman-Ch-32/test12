import logging

from faststream import FastStream

from app.clients.payment_gateway import PaymentGatewayClient
from app.clients.webhook import WebhookClient
from app.core.logging import configure_logging
from app.db.session import SessionFactory
from app.messaging import PAYMENTS_EXCHANGE, PAYMENTS_NEW_QUEUE, create_broker
from app.schemas.payment import PaymentTaskMessage
from app.services.payment_processor import PaymentProcessor


configure_logging()
logger = logging.getLogger(__name__)

broker = create_broker()
application = FastStream(broker)

processor = PaymentProcessor(
    session_factory=SessionFactory,
    broker=broker,
    payment_gateway=PaymentGatewayClient(),
    webhook_client=WebhookClient(),
)


@broker.subscriber(
    queue=PAYMENTS_NEW_QUEUE,
    exchange=PAYMENTS_EXCHANGE,
)
async def consume_payment(message: PaymentTaskMessage) -> None:
    logger.info('Получено сообщение по платежу: %s', message.payment_id)
    await processor.process(message)
