"""PostgreSQL integration tests for /doctor HttpOnly sessions, CSRF, and 3-way WhatsApp config."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from main import create_app
from predylics.api.doctor_session import CSRF_HEADER_NAME, SESSION_COOKIE_NAME
from predylics.config import Settings
from predylics.prescriptions.auth import create_doctor
from predylics.prescriptions.models import Doctor
from predylics.storage.store import LocalPrivateStorage

pytestmark = pytest.mark.asyncio

ROOT = Path(__file__).resolve().parents[2]
ORD_P01 = ROOT / "ordonnance-P01.pdf"


@pytest_asyncio.fixture
async def console_env(
    sessions: async_sessionmaker[AsyncSession],
    messaging: Settings,
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], str, Doctor]]:
    settings = messaging.model_copy(
        update={
            "orders_phone_id": "100",
            "medical_phone_id": "200",
            "whatsapp_access_token": SecretStr("EAAG-secret-provider-token-must-never-leak"),
            "medical_storage_dir": tmp_path / "vault",
        }
    )
    app = create_app(settings)
    app.state.medical_storage = LocalPrivateStorage(tmp_path / "vault")
    async with app.router.lifespan_context(app):
        app.state.sessions = sessions
        async with sessions() as db, db.begin():
            doctor, token = await create_doctor(
                db, username="dr.console", display_name="Dr Console"
            )
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            yield client, sessions, token, doctor


async def test_doctor_session_csrf_and_three_distinct_whatsapp_settings(
    console_env: tuple[AsyncClient, async_sessionmaker, str, Doctor],
) -> None:
    client, sessions, token, doctor = console_env

    # Unauthenticated session check fails closed.
    assert (await client.get("/api/medical/session/me")).status_code == 401
    assert (
        await client.post("/api/medical/session/login", json={"token": "invalid-token-value"})
    ).status_code == 401

    # Login sets HttpOnly SameSite=strict cookie and returns CSRF token (never raw doctor token).
    login = await client.post("/api/medical/session/login", json={"token": token})
    assert login.status_code == 200
    body = login.json()
    assert body["authenticated"] is True
    assert body["doctor"]["username"] == "dr.console"
    assert token not in login.text
    csrf = body["csrf_token"]
    set_cookie = login.headers.get("set-cookie", "").lower()
    assert SESSION_COOKIE_NAME in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie

    # Session check succeeds with cookie alone.
    me = await client.get("/api/medical/session/me")
    assert me.status_code == 200 and me.json()["csrf_token"] == csrf

    # CSRF protection blocks cookie-authenticated mutations without matching X-CSRF-Token.
    no_csrf = await client.post(
        "/api/medical/patients",
        json={"patient_key": "P01", "whatsapp_number": "+33600000001"},
    )
    assert no_csrf.status_code == 403 and no_csrf.json()["detail"] == "csrf_validation_failed"

    bad_origin = await client.post(
        "/api/medical/patients",
        headers={CSRF_HEADER_NAME: csrf, "Origin": "https://evil.example"},
        json={"patient_key": "P01", "whatsapp_number": "+33600000001"},
    )
    assert bad_origin.status_code == 403

    csrf_headers = {CSRF_HEADER_NAME: csrf, "Origin": "http://testserver"}

    # Configuration: never exposes provider access tokens; doctor contact is distinct from Meta ID.
    cfg = await client.get("/api/medical/config")
    assert cfg.status_code == 200
    assert "EAAG-secret-provider-token" not in cfg.text
    cfg_json = cfg.json()
    assert cfg_json["business_id"] == "200"
    assert cfg_json["doctor_contact_e164"] is None
    assert cfg_json["whatsapp_access_token_configured"] is True

    # Register patient P01 with patient WhatsApp number.
    reg = await client.post(
        "/api/medical/patients",
        headers=csrf_headers,
        json={"patient_key": "P01", "whatsapp_number": "+33600000001"},
    )
    assert reg.status_code == 201
    patient_id = reg.json()["patient_id"]

    # Update doctor contact number: distinct from Meta Phone Number ID and keeps patient active.
    contact = await client.put(
        "/api/medical/config/contact-number",
        headers=csrf_headers,
        json={"contact_number": "+33612345678"},
    )
    assert contact.status_code == 200
    assert contact.json()["doctor_contact_e164"] == "+33612345678"
    assert contact.json()["business_id"] == "200"

    patients_after = (await client.get("/api/medical/patients")).json()
    assert len(patients_after) == 1
    assert patients_after[0]["active"] is True
    assert patients_after[0]["whatsapp_e164"] == "+33600000001"
    assert patients_after[0]["business_id"] == "200"

    # Upload prescription PDF -> starts pending, listed via GET /api/medical/prescriptions.
    upload = await client.post(
        f"/api/medical/patients/{patient_id}/prescriptions",
        headers=csrf_headers,
        files={"file": ("ordonnance-P01.pdf", ORD_P01.read_bytes(), "application/pdf")},
    )
    assert upload.status_code == 201
    auth_id = upload.json()["authorization_id"]
    assert upload.json()["authorization_status"] == "pending"

    prescriptions = (await client.get("/api/medical/prescriptions")).json()
    assert len(prescriptions) == 1
    assert prescriptions[0]["patient_key"] == "P01"
    assert prescriptions[0]["authorization_status"] == "pending"

    # Explicit doctor authorization and revocation via session + CSRF.
    approved = await client.post(
        f"/api/medical/authorizations/{auth_id}/authorize",
        headers=csrf_headers,
        json={"supersede_existing": True},
    )
    assert approved.status_code == 200 and approved.json()["status"] == "authorized"

    revoked = await client.post(
        f"/api/medical/authorizations/{auth_id}/revoke",
        headers=csrf_headers,
        json={"reason": "posology_updated"},
    )
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"

    # Audit trail captures session and doctor actions.
    audit_actions = {row["action"] for row in (await client.get("/api/medical/audit")).json()}
    assert {
        "doctor_session_login",
        "doctor_contact_update",
        "patient_register",
        "prescription_upload",
        "authorization_approve",
        "authorization_revoke",
    }.issubset(audit_actions)

    # Logout clears the HttpOnly session cookie.
    logout = await client.post("/api/medical/session/logout", headers=csrf_headers)
    assert logout.status_code == 200
    assert (await client.get("/api/medical/patients")).status_code == 401

    # Re-login then revoke doctor account in DB -> live session immediately rejected.
    login2 = await client.post("/api/medical/session/login", json={"token": token})
    assert login2.status_code == 200
    async with sessions() as db, db.begin():
        await db.execute(
            update(Doctor).where(Doctor.id == doctor.id).values(revoked_at=datetime.now(UTC))
        )
    assert (await client.get("/api/medical/patients")).status_code == 401
