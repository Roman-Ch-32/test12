from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import validate_api_key
from app.db.session import get_session
from app.schemas.payment import (
    PaymentAcceptedResponse,
    PaymentCreateRequest,
    PaymentDetailResponse,
)
from app.services.payment_service import PaymentService


router = APIRouter(
    prefix='/payments',
    tags=['payments'],
    dependencies=[Depends(validate_api_key)],
)


@router.post(
    '',
    response_model=PaymentAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_payment(
    request: Request,
    background_tasks: BackgroundTasks,
    payload: PaymentCreateRequest,
    idempotency_key: Annotated[str, Header(alias='Idempotency-Key')],
    session: AsyncSession = Depends(get_session),
) -> PaymentAcceptedResponse:
    payment_service = PaymentService(session)
    payment = await payment_service.create_payment(
        payload=payload,
        idempotency_key=idempotency_key,
    )

    background_tasks.add_task(request.app.state.outbox_dispatcher.dispatch_once)

    return PaymentAcceptedResponse.model_validate(payment)


@router.get(
    '/{payment_id}',
    response_model=PaymentDetailResponse,
)
async def get_payment(
    payment_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PaymentDetailResponse:
    payment_service = PaymentService(session)
    return await payment_service.get_payment(payment_id)
