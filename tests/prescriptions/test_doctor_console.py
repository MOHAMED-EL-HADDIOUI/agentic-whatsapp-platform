"""Security and contract tests for the FastAPI /doctor console and session/CSRF layer."""

import hashlib
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from starlette.requests import Request

from main import create_app
from predylics.api.doctor_session import (
    CSRF_HEADER_NAME,
    create_session_cookie_value,
    decode_session_cookie_value,
    verify_csrf,
)
from predylics.config import Settings


def _fake_request(method: str, headers: dict[str, str] | None = None) -> Request:
    raw_headers = [(b"host", b"testserver")]
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("ascii"), v.encode("ascii")))
    return Request(
        {"type": "http", "method": method, "path": "/api/medical/patients", "headers": raw_headers}
    )


@pytest.mark.asyncio
async def test_doctor_console_serves_five_sections_with_strict_security_headers(
    messaging: Settings,
) -> None:
    app = create_app(messaging)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        page = await client.get("/doctor")
        assert page.status_code == 200
        assert "text/html" in page.headers["content-type"]
        csp = page.headers["content-security-policy"]
        assert "script-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "object-src 'none'" in csp
        assert page.headers["x-frame-options"] == "DENY"
        assert page.headers["x-content-type-options"] == "nosniff"
        assert page.headers["cache-control"] == "no-store"

        html = page.text
        assert "Predylics — Espace Médecin" in html
        for section in (
            "Patients",
            "Ordonnances",
            "Autorisations",
            "Configuration",
            "Historique &amp; traçabilité",
        ):
            assert section in html

        css = await client.get("/doctor/styles.css")
        assert css.status_code == 200
        assert "text/css" in css.headers["content-type"]

        js = await client.get("/doctor/app.js")
        assert js.status_code == 200
        assert "javascript" in js.headers["content-type"]
        # Enforce zero browser credential storage and zero raw innerHTML sinks.
        assert "localStorage." not in js.text
        assert "sessionStorage." not in js.text
        assert "innerHTML" not in js.text
        assert CSRF_HEADER_NAME in js.text


def test_session_cookie_roundtrip_tamper_and_csrf_verification(messaging: Settings) -> None:
    doc_id = uuid4()
    token_hash = hashlib.sha256(b"doctor-secret-token").digest()
    sealed, csrf = create_session_cookie_value(messaging, doctor_id=doc_id, token_hash=token_hash)

    claims = decode_session_cookie_value(messaging, sealed)
    assert claims is not None
    assert claims.doctor_id == doc_id
    assert claims.csrf_token == csrf

    # Tampered cookie or different encryption key must fail closed.
    assert decode_session_cookie_value(messaging, sealed[:-2] + "AA") is None
    other_settings = messaging.model_copy(
        update={"message_encryption_key": SecretStr(Fernet.generate_key().decode())}
    )
    assert decode_session_cookie_value(other_settings, sealed) is None

    # Safe methods pass without CSRF header; mutations require exact CSRF + same origin.
    assert verify_csrf(_fake_request("GET"), claims) is True
    assert verify_csrf(_fake_request("POST"), claims) is False
    assert verify_csrf(_fake_request("POST", {CSRF_HEADER_NAME: "wrong"}), claims) is False
    assert (
        verify_csrf(
            _fake_request(
                "POST", {CSRF_HEADER_NAME: csrf, "Origin": "https://attacker.example.com"}
            ),
            claims,
        )
        is False
    )
    assert (
        verify_csrf(
            _fake_request("POST", {CSRF_HEADER_NAME: csrf, "Origin": "http://testserver"}),
            claims,
        )
        is True
    )
