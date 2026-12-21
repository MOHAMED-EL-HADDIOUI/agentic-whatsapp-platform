"""Deterministic patient clinical ID and E.164 WhatsApp number normalization."""

import re

_E164_RE = re.compile(r"^\+[1-9][0-9]{6,14}$")
_BARE_DIGITS_RE = re.compile(r"^[1-9][0-9]{6,14}$")
_PATIENT_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")
_FORMATTING_CHARS = str.maketrans("", "", " \t\r\n-.()")


class IdentityError(ValueError):
    """Structured identity rejection code safe for audit logs."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


def normalize_e164(raw: str, *, allow_bare_digits: bool = False) -> str:
    """Normalize a phone number to canonical E.164 (+<country><number>)."""
    if not isinstance(raw, str):
        raise IdentityError("invalid_e164")
    cleaned = raw.translate(_FORMATTING_CHARS)
    if not cleaned or not cleaned.isascii():
        raise IdentityError("invalid_e164")
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if cleaned.startswith("+"):
        if not _E164_RE.fullmatch(cleaned):
            raise IdentityError("invalid_e164")
        return cleaned
    if allow_bare_digits and _BARE_DIGITS_RE.fullmatch(cleaned):
        return "+" + cleaned
    raise IdentityError("invalid_e164")


def whatsapp_sender_id(e164: str) -> str:
    """Convert normalized E.164 (+336...) to Meta WhatsApp Cloud API sender digits (336...)."""
    normalized = normalize_e164(e164)
    return normalized[1:]


def normalize_patient_key(raw: str) -> str:
    """Normalize and validate an external clinical patient identifier (e.g. P01)."""
    if not isinstance(raw, str):
        raise IdentityError("invalid_patient_key")
    cleaned = raw.strip().upper()
    if not _PATIENT_KEY_RE.fullmatch(cleaned):
        raise IdentityError("invalid_patient_key")
    return cleaned


def normalize_business_id(raw: str) -> str:
    """Validate a WhatsApp Business phone number ID."""
    if not isinstance(raw, str):
        raise IdentityError("invalid_business_id")
    cleaned = raw.strip()
    if not (cleaned.isascii() and cleaned.isdigit() and 1 <= len(cleaned) <= 128):
        raise IdentityError("invalid_business_id")
    return cleaned
