import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel, Field


class WebhookEvent(BaseModel):
    attempt: int
    received_at: datetime
    response_status: int
    headers: dict[str, str]
    payload: dict[str, Any]


class WebhookControlRequest(BaseModel):
    failures_remaining: int = Field(default=0, ge=0)
    status_code: int = Field(default=500, ge=100, le=599)
    delay_seconds: float = Field(default=0, ge=0, le=30)


@dataclass(slots=True)
class WebhookMockState:
    events: list[WebhookEvent] = field(default_factory=list)
    failures_remaining: int = 0
    failure_status_code: int = 500
    delay_seconds: float = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


state = WebhookMockState()
app = FastAPI(title='Webhook Mock', version='0.1.0')


@app.get('/health')
async def healthcheck() -> dict[str, str]:
    return {'status': 'ok', 'service': 'webhook-mock'}


@app.get('/events')
async def list_events(payment_id: str | None = None) -> dict[str, Any]:
    async with state.lock:
        events = list(state.events)

    if payment_id is not None:
        events = [event for event in events if str(event.payload.get('id')) == payment_id]

    return {
        'count': len(events),
        'events': [event.model_dump(mode='json') for event in events],
    }


@app.delete('/events')
async def reset_events() -> dict[str, str]:
    async with state.lock:
        state.events.clear()
        state.failures_remaining = 0
        state.failure_status_code = 500
        state.delay_seconds = 0

    return {'status': 'reset'}


@app.post('/control')
async def configure_behavior(payload: WebhookControlRequest) -> dict[str, Any]:
    async with state.lock:
        state.failures_remaining = payload.failures_remaining
        state.failure_status_code = payload.status_code
        state.delay_seconds = payload.delay_seconds

    return payload.model_dump(mode='json')


@app.post('/webhook')
async def receive_webhook(request: Request) -> Response:
    payload = await request.json()

    async with state.lock:
        if state.delay_seconds > 0:
            await asyncio.sleep(state.delay_seconds)

        response_status = 200
        if state.failures_remaining > 0:
            state.failures_remaining -= 1
            response_status = state.failure_status_code

        payment_id = str(payload.get('id'))
        attempt = (
            sum(1 for event in state.events if str(event.payload.get('id')) == payment_id) + 1
        )
        state.events.append(
            WebhookEvent(
                attempt=attempt,
                received_at=datetime.now(UTC),
                response_status=response_status,
                headers=dict(request.headers.items()),
                payload=payload,
            ),
        )

    return Response(status_code=response_status)
