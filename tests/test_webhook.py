import hmac
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from main import create_app
from predylics.config import Settings

PATH = "/webhooks/whatsapp"


def sign(body: bytes) -> dict[str, str]:
    digest = hmac.digest(b"test-signature-secret", body, "sha256").hex()
    return {"X-Hub-Signature-256": "sha256=" + digest}


def test_incomplete_or_conflicting_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDERS_PHONE_ID", "100")
    with pytest.raises(ValidationError):
        Settings()


def test_rejects_shared_number(messaging: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEDICAL_PHONE_ID", "100")
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.asyncio
async def test_disabled_route(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "MESSAGE_ENCRYPTION_KEY"):
        monkeypatch.setenv(name, "")
    app = create_app(Settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get(PATH)).status_code == 404


@pytest.mark.asyncio
async def test_subscribe_and_reject_tampering(messaging: Settings) -> None:
    app = create_app(messaging.model_copy(update={"webhook_max_bytes": 128}))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        params = {
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "01234",
        }
        response = await client.get(PATH, params=params)
        assert response.status_code == 200 and response.text == "01234"
        params["hub.verify_token"] = "wrong"
        assert (await client.get(PATH, params=params)).status_code == 403
        body = b'{"object":"whatsapp_business_account","entry":[]}'
        assert (await client.post(PATH, content=body)).status_code == 403
        assert (await client.post(PATH, content=body + b" ", headers=sign(body))).status_code == 403
        assert (await client.post(PATH, content=body, headers=sign(body))).status_code == 200
        assert (await client.post(PATH, content=b"{", headers=sign(b"{"))).status_code == 400
        huge = b"x" * 129
        assert (await client.post(PATH, content=huge, headers=sign(huge))).status_code == 413


@pytest.mark.asyncio
async def test_durable_ack_requires_database(messaging: Settings) -> None:
    app = create_app(messaging)
    body = b"""{"object":"whatsapp_business_account","entry":[{"changes":[
      {"field":"messages","value":{"metadata":{"phone_number_id":"100"},
      "messages":[{"id":"m","from":"123","type":"text","text":{"body":"private"}}]}}
    ]}]}"""
    failure = AsyncMock(side_effect=OperationalError("private", {}, Exception("private")))
    with patch("predylics.api.webhook.persist_batch", failure):
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
        ):
            response = await client.post(PATH, content=body, headers=sign(body))
    assert response.status_code == 503
    assert "private" not in response.text
