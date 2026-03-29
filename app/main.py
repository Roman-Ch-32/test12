import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.logging import configure_logging
from app.core.settings import settings
from app.db.session import SessionFactory, engine
from app.messaging import create_broker
from app.services.outbox_dispatcher import OutboxDispatcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()

    broker = create_broker()
    await broker.connect()

    outbox_dispatcher = OutboxDispatcher(
        session_factory=SessionFactory,
        broker=broker,
    )
    outbox_task = asyncio.create_task(outbox_dispatcher.run())

    app.state.outbox_dispatcher = outbox_dispatcher

    yield

    outbox_dispatcher.stop()
    await outbox_task
    await broker.close()
    await engine.dispose()


app = FastAPI(
    title='Payment Service',
    version='0.1.0',
    lifespan=lifespan,
)

app.include_router(api_router)


@app.get('/health', tags=['health'])
async def healthcheck() -> dict[str, str]:
    return {'status': 'ok', 'service': settings.app_name}
