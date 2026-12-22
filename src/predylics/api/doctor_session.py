"""Encrypted HttpOnly browser sessions and synchronizer-token CSRF protection for /doctor.

Never stores raw doctor credentials in browser storage or exposes secrets to JavaScript.
"""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Request, Response

from predylics.config import Settings

SESSION_COOKIE_NAME = "predylics_doctor_session"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_TTL_SECONDS = 8 * 60 * 60
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True, slots=True)
class SessionClaims:
    doctor_id: UUID
    token_fingerprint: str
    csrf_token: str
    expires_at: datetime


def _derive_session_fernet(settings: Settings) -> Fernet:
    """Derive a domain-separated Fernet key from MESSAGE_ENCRYPTION_KEY for browser sessions."""
    if settings.message_encryption_key is None:
        raise ValueError("Messaging encryption key required for doctor sessions")
    material = settings.message_encryption_key.get_secret_value().encode("utf-8")
    derived = hmac.new(material, b"predylics:doctor-session:v1", hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def token_fingerprint(token_hash: bytes) -> str:
    return token_hash[:8].hex()


def create_session_cookie_value(
    settings: Settings,
    *,
    doctor_id: UUID,
    token_hash: bytes,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> tuple[str, str]:
    """Return (sealed_cookie_value, csrf_token)."""
    fernet = _derive_session_fernet(settings)
    csrf_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    payload = {
        "sub": str(doctor_id),
        "fp": token_fingerprint(token_hash),
        "csrf": csrf_token,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    sealed = fernet.encrypt(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode(
        "ascii"
    )
    return sealed, csrf_token


def decode_session_cookie_value(
    settings: Settings,
    cookie_value: str,
    *,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> SessionClaims | None:
    """Verify signature, encryption, and expiration of a doctor session cookie."""
    if not cookie_value or len(cookie_value) > 2048:
        return None
    try:
        fernet = _derive_session_fernet(settings)
        raw = fernet.decrypt(cookie_value.encode("ascii"), ttl=ttl_seconds)
        data = json.loads(raw.decode("utf-8"))
        doctor_id = UUID(data["sub"])
        fp = str(data["fp"])
        csrf = str(data["csrf"])
        exp = datetime.fromtimestamp(int(data["exp"]), tz=UTC)
    except (ValueError, KeyError, TypeError, InvalidToken):
        return None
    if not fp or not csrf or exp <= datetime.now(UTC):
        return None
    return SessionClaims(
        doctor_id=doctor_id,
        token_fingerprint=fp,
        csrf_token=csrf,
        expires_at=exp,
    )


def set_session_cookie(response: Response, request: Request, sealed_value: str) -> None:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    is_https = request.url.scheme == "https" or forwarded_proto == "https"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=sealed_value,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=is_https,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    is_https = request.url.scheme == "https" or forwarded_proto == "https"
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=is_https,
        samesite="strict",
        path="/",
    )


def verify_same_origin(request: Request) -> bool:
    """Reject cross-origin browser mutations when Origin or Referer is present."""
    host = request.headers.get("host", "").strip().lower()
    origin = request.headers.get("origin", "").strip()
    if origin:
        parsed = urlparse(origin)
        if not parsed.netloc or parsed.netloc.lower() != host:
            return False
    referer = request.headers.get("referer", "").strip()
    if not origin and referer:
        parsed = urlparse(referer)
        if not parsed.netloc or parsed.netloc.lower() != host:
            return False
    return True


def verify_csrf(request: Request, claims: SessionClaims) -> bool:
    """Enforce same-origin and constant-time synchronizer CSRF token on unsafe methods."""
    if request.method.upper() in SAFE_METHODS:
        return True
    if not verify_same_origin(request):
        return False
    supplied = request.headers.get(CSRF_HEADER_NAME, "").strip()
    if not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), claims.csrf_token.encode("utf-8"))
