"""Doctor authentication using hashed high-entropy bearer tokens."""

import hashlib
import hmac
import re
import secrets
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.prescriptions.models import Doctor

_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")


def hash_token(raw_token: str) -> bytes:
    if not raw_token or not raw_token.strip():
        raise ValueError("Empty token")
    return hashlib.sha256(raw_token.encode("utf-8")).digest()


def generate_doctor_token() -> tuple[str, bytes]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


async def create_doctor(
    db: AsyncSession, *, username: str, display_name: str
) -> tuple[Doctor, str]:
    """Create an active doctor account inside session.begin(). Returns (doctor, plaintext_token)."""
    normalized_user = username.strip().lower()
    if not _USERNAME_RE.fullmatch(normalized_user):
        raise ValueError("invalid_username")
    cleaned_name = display_name.strip()
    if not cleaned_name or len(cleaned_name) > 150:
        raise ValueError("invalid_display_name")
    existing = await db.scalar(select(Doctor.id).where(Doctor.username == normalized_user))
    if existing is not None:
        raise ValueError("duplicate_username")
    token, token_hash = generate_doctor_token()
    doctor = Doctor(username=normalized_user, display_name=cleaned_name, token_hash=token_hash)
    db.add(doctor)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=doctor.id,
            actor_role="admin",
            action="doctor_register",
            outcome="created",
            resource_id=doctor.id,
        )
    )
    return doctor, token


async def authenticate_doctor(db: AsyncSession, raw_token: str) -> Doctor | None:
    """Resolve an active, unrevoked doctor from a bearer token using constant-time comparison."""
    try:
        digest = hash_token(raw_token)
    except ValueError:
        return None
    doctor = await db.scalar(
        select(Doctor).where(
            Doctor.token_hash == digest,
            Doctor.revoked_at.is_(None),
            Doctor.role == "doctor",
        )
    )
    if doctor is None or not hmac.compare_digest(doctor.token_hash, digest):
        return None
    return doctor


async def get_active_doctor_by_id(db: AsyncSession, doctor_id: UUID) -> Doctor | None:
    """Resolve an active, unrevoked doctor by internal UUID (used for live session validation)."""
    return await db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id,
            Doctor.revoked_at.is_(None),
            Doctor.role == "doctor",
        )
    )


def record_doctor_session_event(
    db: AsyncSession, *, doctor_id: UUID, action: str, outcome: str
) -> None:
    """Append an immutable audit record for doctor session login/logout."""
    db.add(
        AuditEvent(
            correlation_id=doctor_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action=action,
            outcome=outcome,
            resource_id=doctor_id,
        )
    )
