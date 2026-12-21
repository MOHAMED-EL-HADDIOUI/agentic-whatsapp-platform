"""Authenticate stored messages and bind them to their original queue records."""

import base64
import hmac
from uuid import UUID

from cryptography.fernet import Fernet
from pydantic import BaseModel, Field

from predylics.config import Settings
from predylics.whatsapp.events import Incoming


class Reply(BaseModel):
    inbox_id: UUID
    action_key: str
    recipient: str = Field(repr=False)
    text: str = Field(repr=False)


class Envelopes:
    def __init__(self, settings: Settings) -> None:
        if not settings.message_encryption_key:
            raise ValueError("Messaging is disabled")
        key = settings.message_encryption_key.get_secret_value()
        self.cipher = Fernet(key)
        self._identity_key = hmac.digest(
            base64.urlsafe_b64decode(key), b"sender-index-v1", "sha256"
        )

    def sender_key(self, business: str, sender: str) -> str:
        return hmac.digest(self._identity_key, f"{business}:{sender}".encode(), "sha256").hex()

    def seal(self, payload: Incoming | Reply) -> bytes:
        return self.cipher.encrypt(payload.model_dump_json().encode())
