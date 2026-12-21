"""Transport deduplication and durable send intents. Store opaque sender keys only."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from predylics.db.base import Base
from predylics.db.record import Record


class Inbox(Record, Base):
    __tablename__ = "inbox"
    ordinal: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("business_id", "provider_message_id"),
        UniqueConstraint("id", "business_id", "sender_key"),
        CheckConstraint("workflow IN ('orders', 'prescriptions')", name="workflow"),
        CheckConstraint("state IN ('pending', 'processing', 'done', 'failed')", name="state"),
        CheckConstraint("attempts >= 0", name="attempts"),
        CheckConstraint(
            "(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name="lease",
        ),
        Index("ix_inbox_queue", "state", "lease_until", "created_at"),
        Index("ix_inbox_thread", "business_id", "sender_key", "created_at"),
    )

    business_id: Mapped[str] = mapped_column(String(128))
    sender_key: Mapped[str] = mapped_column(String(128))
    provider_message_id: Mapped[str] = mapped_column(String(256))
    workflow: Mapped[str] = mapped_column(String(24))
    encrypted_payload: Mapped[bytes | None]
    state: Mapped[str] = mapped_column(String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(server_default="0")
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Outbox(Record, Base):
    __tablename__ = "outbox"
    ordinal: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    dispatch_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("id", "inbox_id"),
        CheckConstraint(
            "state IN ('pending', 'dispatching', 'accepted', 'delivered', 'unknown', 'failed')",
            name="state",
        ),
        CheckConstraint("attempts >= 0", name="attempts"),
        Index("ix_outbox_queue", "state", "created_at"),
    )

    inbox_id: Mapped[UUID] = mapped_column(ForeignKey("inbox.id"), index=True)
    action_key: Mapped[str] = mapped_column(String(160), unique=True)
    encrypted_payload: Mapped[bytes | None]
    state: Mapped[str] = mapped_column(String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(server_default="0")
    provider_message_id: Mapped[str | None] = mapped_column(String(256), unique=True)


class StatusReceipt(Record, Base):
    """Delivery status can arrive before the outbound request finishes."""

    __tablename__ = "status_receipts"
    __table_args__ = (
        UniqueConstraint("business_id", "provider_message_id", "status"),
        CheckConstraint("status IN ('sent', 'delivered', 'read', 'failed')", name="status"),
    )

    business_id: Mapped[str] = mapped_column(String(128))
    provider_message_id: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(16))
