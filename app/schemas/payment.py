import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.models.enums import Currency, PaymentStatus
from app.models.payment import Payment


class PaymentCreateRequest(BaseModel):
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    webhook_url: HttpUrl


class PaymentAcceptedResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )

    payment_id: uuid.UUID = Field(validation_alias='id')
    status: PaymentStatus
    created_at: datetime


class PaymentDetailResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )

    id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any] = Field(
        validation_alias='payload_metadata',
        serialization_alias='metadata',
    )
    status: PaymentStatus
    webhook_url: HttpUrl
    created_at: datetime
    processed_at: datetime | None
    webhook_delivered_at: datetime | None

    @classmethod
    def from_payment(cls, payment: Payment) -> 'PaymentDetailResponse':
        return cls(
            id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
            description=payment.description,
            metadata=payment.payload_metadata,
            status=payment.status,
            webhook_url=payment.webhook_url,
            created_at=payment.created_at,
            processed_at=payment.processed_at,
            webhook_delivered_at=payment.webhook_delivered_at,
        )


class PaymentTaskMessage(BaseModel):
    payment_id: uuid.UUID
    attempt: int = 0
    error_message: str | None = None


class PaymentWebhookPayload(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )

    id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any] = Field(
        validation_alias='payload_metadata',
        serialization_alias='metadata',
    )
    status: PaymentStatus
    processed_at: datetime | None

    @classmethod
    def from_payment(cls, payment: Payment) -> 'PaymentWebhookPayload':
        return cls(
            id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
            description=payment.description,
            metadata=payment.payload_metadata,
            status=payment.status,
            processed_at=payment.processed_at,
        )
