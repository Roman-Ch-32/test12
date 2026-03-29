import asyncio
import random
from dataclasses import dataclass

from app.models.enums import PaymentStatus


@dataclass(slots=True, frozen=True)
class PaymentGatewayResult:
    status: PaymentStatus


class PaymentGatewayClient:
    async def process(self) -> PaymentGatewayResult:
        # Эмуляция внешнего шлюза.
        await asyncio.sleep(random.uniform(2, 5))

        if random.random() <= 0.9:
            return PaymentGatewayResult(status=PaymentStatus.SUCCEEDED)

        return PaymentGatewayResult(status=PaymentStatus.FAILED)
