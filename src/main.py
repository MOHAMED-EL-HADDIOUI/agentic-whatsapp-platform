"""ASGI application factory. Importing this module opens no connections."""

import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from sqlalchemy.ext.asyncio import async_sessionmaker

from predylics.api.doctor_console import router as doctor_console_router
from predylics.api.errors import register_exception_handlers
from predylics.api.medical import router as medical_router
from predylics.api.status import router
from predylics.api.webhook import router as webhook_router
from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.logging import configure_logging, request_id_var

logger = logging.getLogger("predylics.lifecycle")
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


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

    @app.middleware("http")
    async def correlate_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "").strip()
        req_id = incoming if _SAFE_REQUEST_ID_RE.fullmatch(incoming) else str(uuid4())
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_var.reset(token)

    register_exception_handlers(app)
    app.include_router(router)
    app.include_router(medical_router)
    app.include_router(doctor_console_router)
    if config.whatsapp_app_secret:
        app.include_router(webhook_router)
    return app
