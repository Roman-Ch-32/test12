import asyncio
import logging

from app.core.logging import configure_logging
from app.messaging import (
    DLX_EXCHANGE,
    PAYMENTS_DLQ_QUEUE,
    PAYMENTS_DLQ_ROUTING_KEY,
    PAYMENTS_EXCHANGE,
    PAYMENTS_NEW_QUEUE,
    PAYMENTS_NEW_ROUTING_KEY,
    PAYMENTS_RETRY_1_QUEUE,
    PAYMENTS_RETRY_2_QUEUE,
    PAYMENTS_RETRY_3_QUEUE,
    RETRY_EXCHANGE,
    create_broker,
)


logger = logging.getLogger(__name__)


async def prepare_topology() -> None:
    configure_logging()

    broker = create_broker()
    await broker.connect()

    payments_exchange = await broker.declare_exchange(PAYMENTS_EXCHANGE)
    retry_exchange = await broker.declare_exchange(RETRY_EXCHANGE)
    dlx_exchange = await broker.declare_exchange(DLX_EXCHANGE)

    payments_queue = await broker.declare_queue(PAYMENTS_NEW_QUEUE)
    await payments_queue.bind(
        payments_exchange,
        routing_key=PAYMENTS_NEW_ROUTING_KEY,
    )

    retry_1_queue = await broker.declare_queue(PAYMENTS_RETRY_1_QUEUE)
    await retry_1_queue.bind(retry_exchange, routing_key=PAYMENTS_RETRY_1_QUEUE.name)

    retry_2_queue = await broker.declare_queue(PAYMENTS_RETRY_2_QUEUE)
    await retry_2_queue.bind(retry_exchange, routing_key=PAYMENTS_RETRY_2_QUEUE.name)

    retry_3_queue = await broker.declare_queue(PAYMENTS_RETRY_3_QUEUE)
    await retry_3_queue.bind(retry_exchange, routing_key=PAYMENTS_RETRY_3_QUEUE.name)

    dlq_queue = await broker.declare_queue(PAYMENTS_DLQ_QUEUE)
    await dlq_queue.bind(dlx_exchange, routing_key=PAYMENTS_DLQ_ROUTING_KEY)

    await broker.close()
    logger.info('Топология RabbitMQ подготовлена')


if __name__ == '__main__':
    asyncio.run(prepare_topology())
