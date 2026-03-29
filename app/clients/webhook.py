import httpx

from app.core.settings import settings
from app.schemas.payment import PaymentWebhookPayload


class WebhookClient:
    async def send(self, webhook_url: str, payload: PaymentWebhookPayload) -> None:
        async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds) as client:
            response = await client.post(
                webhook_url,
                json=payload.model_dump(mode='json'),
            )
            response.raise_for_status()
