"""ASGI application factory. Importing this module opens no connections."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from predylics.api.doctor_console import router as doctor_console_router
from predylics.api.errors import register_exception_handlers
from predylics.api.medical import router as medical_router
from predylics.api.status import router
from predylics.api.webhook import router as webhook_router
from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.logging import configure_logging

logger = logging.getLogger("predylics.lifecycle")


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level)
        engine = create_engine(config)
        try:
            app.state.settings = config
            app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
            logger.info("startup_complete")
            yield
        finally:
            await engine.dispose()
            logger.info("shutdown_complete")

    app = FastAPI(title="Predylics", lifespan=lifespan)
    register_exception_handlers(app)
    app.include_router(router)
    app.include_router(medical_router)
    app.include_router(doctor_console_router)
    if config.whatsapp_app_secret:
        app.include_router(webhook_router)
    return app
