from typing import Annotated

from fastapi import Header, HTTPException, status

from app.core.settings import settings


async def validate_api_key(
    x_api_key: Annotated[str | None, Header(alias='X-API-Key')] = None,
) -> None:
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Неверный API ключ',
        )
