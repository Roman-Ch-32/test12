from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from app.models.enums import Currency, PaymentStatus
from app.models.payment import Payment
from app.schemas.payment import PaymentDetailResponse, PaymentWebhookPayload


def _build_payment() -> Payment:
    return Payment(
        id=uuid4(),
        amount=Decimal('1500.00'),
        currency=Currency.RUB,
        description='Оплата заказа #42',
        payload_metadata={'order_id': '42', 'source': 'schema-test'},
        status=PaymentStatus.SUCCEEDED,
        idempotency_key='schema-test-key',
        webhook_url='https://example.com/webhook',
        created_at=datetime(2026, 3, 29, 18, 0, tzinfo=UTC),
        processed_at=datetime(2026, 3, 29, 18, 0, 3, tzinfo=UTC),
        webhook_delivered_at=None,
    )


def test_payment_detail_response_uses_payload_metadata_not_sqlalchemy_metadata() -> None:
    payment = _build_payment()

    response = PaymentDetailResponse.from_payment(payment)

    assert response.metadata == {'order_id': '42', 'source': 'schema-test'}


def test_payment_webhook_payload_uses_payload_metadata_not_sqlalchemy_metadata() -> None:
    payment = _build_payment()

    payload = PaymentWebhookPayload.from_payment(payment)

    assert payload.metadata == {'order_id': '42', 'source': 'schema-test'}
