from uuid import UUID

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from predylics.db.base import Base
from predylics.db.record import Record


class AuditEvent(Record, Base):
    """Use internal references and reason codes. No raw payload or exception text."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_trace", "correlation_id", "created_at"),)

    correlation_id: Mapped[UUID]
    actor_id: Mapped[UUID | None]
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(32))
    reason_code: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[UUID | None]
    version: Mapped[int | None]
