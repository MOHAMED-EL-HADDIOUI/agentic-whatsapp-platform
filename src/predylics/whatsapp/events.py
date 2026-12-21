"""Parse only signed WhatsApp notifications. Never route on unverified profile names."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from predylics.config import Settings

type ProviderId = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[^\s\x00]+$")]


class Message(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: ProviderId
    sender: str = Field(alias="from", pattern=r"^[0-9]{1,32}$")
    timestamp: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    type: str
    text: dict[str, object] | None = None
    audio: dict[str, object] | None = None
    document: dict[str, object] | None = None


class Status(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: ProviderId
    status: str
    timestamp: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    recipient_id: str | None = Field(default=None, pattern=r"^[0-9]{1,32}$")
    errors: list[dict[str, object]] = Field(default_factory=list)


class Metadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    phone_number_id: str


class Value(BaseModel):
    """Unverified contacts/profile metadata is intentionally ignored."""

    model_config = ConfigDict(extra="ignore")

    metadata: Metadata
    messages: list[Message] = Field(default_factory=list)
    statuses: list[Status] = Field(default_factory=list)


class Change(BaseModel):
    model_config = ConfigDict(extra="ignore")

    field: str
    value: dict[str, object]


class Entry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    changes: list[Change]


class Notification(BaseModel):
    model_config = ConfigDict(extra="ignore")

    object: Literal["whatsapp_business_account"]
    entry: list[Entry]


class Incoming(BaseModel):
    business_id: str
    workflow: Literal["orders", "prescriptions"]
    provider_id: str
    sender: str = Field(repr=False)
    kind: Literal["text", "audio", "document"]
    content: str = Field(repr=False)
    timestamp: str | None = None
    mime_type: str | None = None
    filename: str | None = None


class Receipt(BaseModel):
    business_id: str
    provider_id: str
    status: Literal["sent", "delivered", "read", "failed"]
    timestamp: str | None = None
    error_code: int | None = None


def _extract_error_code(errors: list[dict[str, object]]) -> int | None:
    if not errors:
        return None
    raw_code = errors[0].get("code")
    return raw_code if isinstance(raw_code, int) else None


def normalize(
    raw: bytes, settings: Settings, *, medical_phone_id: str | None = None
) -> list[Incoming | Receipt]:
    """Normalize signed Meta WhatsApp webhook notifications without trusting profile metadata."""
    events: list[Incoming | Receipt] = []
    orders_id = settings.effective_orders_phone_id
    active_medical_id = medical_phone_id or settings.effective_medical_phone_id
    shared_mode = bool(orders_id and orders_id == active_medical_id)

    notification = Notification.model_validate_json(raw)
    for entry in notification.entry:
        for change in entry.changes:
            if change.field != "messages":
                continue
            value = Value.model_validate(change.value)
            business = value.metadata.phone_number_id
            if business not in {orders_id, active_medical_id} or not business:
                continue

            for message in value.messages:
                workflow: Literal["orders", "prescriptions"]
                kind: Literal["text", "audio", "document"]
                mime_type: str | None = None
                filename: str | None = None

                if (shared_mode or business == orders_id) and message.type == "text":
                    workflow = "orders"
                    kind = "text"
                    content = (message.text or {}).get("body")
                elif (shared_mode or business == orders_id) and message.type == "audio":
                    workflow = "orders"
                    kind = "audio"
                    audio = message.audio or {}
                    content = audio.get("id")
                    raw_mime = audio.get("mime_type")
                    mime_type = raw_mime if isinstance(raw_mime, str) else None
                elif (shared_mode or business == active_medical_id) and message.type == "document":
                    workflow = "prescriptions"
                    kind = "document"
                    document = message.document or {}
                    raw_mime = document.get("mime_type")
                    if raw_mime != "application/pdf":
                        continue
                    mime_type = raw_mime
                    raw_filename = document.get("filename")
                    filename = raw_filename if isinstance(raw_filename, str) else None
                    content = document.get("id")
                else:
                    continue

                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Invalid message content")
                events.append(
                    Incoming(
                        business_id=business,
                        workflow=workflow,
                        provider_id=message.id,
                        sender=message.sender,
                        kind=kind,
                        content=content,
                        timestamp=message.timestamp,
                        mime_type=mime_type,
                        filename=filename,
                    )
                )

            for status in value.statuses:
                if status.status in ("sent", "delivered", "read", "failed"):
                    events.append(
                        Receipt(
                            business_id=business,
                            provider_id=status.id,
                            status=status.status,  # type: ignore[arg-type]
                            timestamp=status.timestamp,
                            error_code=_extract_error_code(status.errors),
                        )
                    )
    return events
