from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from app.core.settings import settings


PAYMENTS_EXCHANGE: RabbitExchange = RabbitExchange(
    name='payments.events',
    type=ExchangeType.DIRECT,
    durable=True,
)

RETRY_EXCHANGE: RabbitExchange = RabbitExchange(
    name='payments.retry',
    type=ExchangeType.DIRECT,
    durable=True,
)

DLX_EXCHANGE: RabbitExchange = RabbitExchange(
    name='payments.dlx',
    type=ExchangeType.DIRECT,
    durable=True,
)

PAYMENTS_NEW_ROUTING_KEY: str = 'payments.new'
PAYMENTS_DLQ_ROUTING_KEY: str = 'payments.dlq'

PAYMENTS_NEW_QUEUE: RabbitQueue = RabbitQueue(
    name='payments.new',
    durable=True,
    routing_key=PAYMENTS_NEW_ROUTING_KEY,
)

PAYMENTS_RETRY_1_QUEUE: RabbitQueue = RabbitQueue(
    name='payments.retry.1',
    durable=True,
    routing_key='payments.retry.1',
    arguments={
        'x-message-ttl': 1000,
        'x-dead-letter-exchange': PAYMENTS_EXCHANGE.name,
        'x-dead-letter-routing-key': PAYMENTS_NEW_ROUTING_KEY,
    },
)

PAYMENTS_RETRY_2_QUEUE: RabbitQueue = RabbitQueue(
    name='payments.retry.2',
    durable=True,
    routing_key='payments.retry.2',
    arguments={
        'x-message-ttl': 2000,
        'x-dead-letter-exchange': PAYMENTS_EXCHANGE.name,
        'x-dead-letter-routing-key': PAYMENTS_NEW_ROUTING_KEY,
    },
)

PAYMENTS_RETRY_3_QUEUE: RabbitQueue = RabbitQueue(
    name='payments.retry.3',
    durable=True,
    routing_key='payments.retry.3',
    arguments={
        'x-message-ttl': 4000,
        'x-dead-letter-exchange': PAYMENTS_EXCHANGE.name,
        'x-dead-letter-routing-key': PAYMENTS_NEW_ROUTING_KEY,
    },
)

PAYMENTS_DLQ_QUEUE: RabbitQueue = RabbitQueue(
    name='payments.dlq',
    durable=True,
    routing_key=PAYMENTS_DLQ_ROUTING_KEY,
)

RETRY_ROUTING_KEYS: dict[int, str] = {
    1: PAYMENTS_RETRY_1_QUEUE.name,
    2: PAYMENTS_RETRY_2_QUEUE.name,
    3: PAYMENTS_RETRY_3_QUEUE.name,
}


def create_broker() -> RabbitBroker:
    return RabbitBroker(settings.rabbitmq_dsn)
