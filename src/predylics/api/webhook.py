import hmac
from typing import Annotated

from asyncpg import PostgresError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.config import Settings
from predylics.db.session import get_session
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.ingress import persist_batch
from predylics.prescriptions.models import MedicalConfig
from predylics.whatsapp.events import Notification, normalize

router = APIRouter(prefix="/webhooks/whatsapp", tags=["whatsapp"])


@router.get("", response_class=PlainTextResponse)
async def verify(request: Request) -> str:
    config: Settings = request.app.state.settings
    params = request.query_params
    token = config.whatsapp_verify_token
    challenge = params.get("hub.challenge")
    if (
        not token
        or params.get("hub.mode") != "subscribe"
        or not challenge
        or not hmac.compare_digest(
            params.get("hub.verify_token", "").encode(), token.get_secret_value().encode()
        )
    ):
        raise HTTPException(403, "Verification denied")
    return challenge


@router.post("")
async def receive(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> dict[str, bool]:
    config: Settings = request.app.state.settings
    secret = config.whatsapp_app_secret
    signatures = request.headers.getlist("x-hub-signature-256")
    if not secret or len(signatures) != 1:
        raise HTTPException(403, "Invalid signature")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > config.webhook_max_bytes:
            raise HTTPException(413, "Notification too large")
        body.extend(chunk)
    expected = "sha256=" + hmac.digest(secret.get_secret_value().encode(), body, "sha256").hex()
    if not hmac.compare_digest(expected.encode(), signatures[0].encode()):
        raise HTTPException(403, "Invalid signature")
    raw = bytes(body)
    try:
        parsed = Notification.model_validate_json(raw)
        events = normalize(raw, config)
    except ValueError:
        raise HTTPException(400, "Invalid notification") from None
    try:
        if events:
            async with session.begin():
                await persist_batch(session, events, Envelopes(config))
        elif parsed.entry:
            async with session.begin():
                active_med = await session.scalar(
                    select(MedicalConfig.business_id).where(MedicalConfig.active.is_(True))
                )
                if active_med and active_med != config.effective_medical_phone_id:
                    rotated = normalize(raw, config, medical_phone_id=active_med)
                    if rotated:
                        await persist_batch(session, rotated, Envelopes(config))
    except (SQLAlchemyError, OSError, PostgresError):
        raise HTTPException(503, "Storage unavailable") from None
    return {"received": True}
