"""Patient-scoped registrations, doctor controls, private document references and releases."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from predylics.db.base import Base
from predylics.db.record import Record


class Doctor(Record, Base):
    __tablename__ = "doctors"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_sha256"),
        CheckConstraint("role IN ('doctor')", name="role"),
    )

    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(150))
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    role: Mapped[str] = mapped_column(String(24), server_default="doctor")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MedicalConfig(Record, Base):
    """Versioned doctor-controlled receiving WhatsApp business phone ID and doctor contact."""

    __tablename__ = "medical_settings"
    __table_args__ = (
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint(
            r"doctor_contact_e164 IS NULL OR doctor_contact_e164 ~ '^\+[1-9][0-9]{6,14}$'",
            name="doctor_contact_e164",
        ),
        Index(
            "uq_active_medical_config",
            "active",
            unique=True,
            postgresql_where=text("active IS TRUE"),
        ),
    )

    business_id: Mapped[str] = mapped_column(String(128))
    doctor_contact_e164: Mapped[str | None] = mapped_column(String(20))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("doctors.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Patient(Record, Base):
    __tablename__ = "patients"

    patient_key: Mapped[str] = mapped_column(String(128), unique=True)


class Registration(Record, Base):
    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint("id", "patient_id", "business_id", "sender_key"),
        CheckConstraint(
            r"whatsapp_e164 IS NULL OR whatsapp_e164 ~ '^\+[1-9][0-9]{6,14}$'",
            name="e164",
        ),
        Index(
            "uq_active_sender",
            "business_id",
            "sender_key",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index(
            "uq_active_whatsapp_e164",
            "whatsapp_e164",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND whatsapp_e164 IS NOT NULL"),
        ),
        Index(
            "uq_active_patient_registration",
            "patient_id",
            "business_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    patient_id: Mapped[UUID] = mapped_column(ForeignKey("patients.id"), index=True)
    business_id: Mapped[str] = mapped_column(String(128))
    sender_key: Mapped[str] = mapped_column(String(128))
    whatsapp_e164: Mapped[str | None] = mapped_column(String(20))
    verified_by: Mapped[UUID]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[UUID | None]
    revocation_reason: Mapped[str | None] = mapped_column(String(256))


class Report(Record, Base):
    """Enrolled or validated report fingerprint. Receipt is recorded separately."""

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("id", "patient_id"),
        CheckConstraint("octet_length(digest) = 32", name="sha256"),
        CheckConstraint("byte_size IS NULL OR byte_size > 0", name="positive_size"),
    )

    patient_id: Mapped[UUID] = mapped_column(ForeignKey("patients.id"), index=True)
    digest: Mapped[bytes] = mapped_column(unique=True)
    byte_size: Mapped[int | None] = mapped_column(Integer)
    extracted_patient_key: Mapped[str | None] = mapped_column(String(128))


class Prescription(Record, Base):
    __tablename__ = "prescriptions"
    __table_args__ = (
        UniqueConstraint("id", "patient_id"),
        UniqueConstraint("patient_id", "version"),
        UniqueConstraint("object_key", "object_version"),
        CheckConstraint("octet_length(digest) = 32", name="sha256"),
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint("byte_size IS NULL OR byte_size > 0", name="positive_size"),
    )

    patient_id: Mapped[UUID] = mapped_column(ForeignKey("patients.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    object_key: Mapped[str] = mapped_column(String(256))
    object_version: Mapped[str] = mapped_column(String(128))
    digest: Mapped[bytes] = mapped_column(unique=True)
    uploaded_by: Mapped[UUID | None]
    byte_size: Mapped[int | None] = mapped_column(Integer)


class Authorization(Record, Base):
    __tablename__ = "authorizations"
    __table_args__ = (
        ForeignKeyConstraint(["report_id", "patient_id"], ["reports.id", "reports.patient_id"]),
        ForeignKeyConstraint(
            ["prescription_id", "patient_id"], ["prescriptions.id", "prescriptions.patient_id"]
        ),
        ForeignKeyConstraint(
            ["superseded_by_prescription_id", "patient_id"],
            ["prescriptions.id", "prescriptions.patient_id"],
            name="fk_authorizations_superseded_by_prescriptions",
        ),
        UniqueConstraint("id", "patient_id"),
        UniqueConstraint("id", "report_id", "patient_id"),
        Index(
            "uq_active_report_grant",
            "report_id",
            unique=True,
            postgresql_where=text(
                "revoked_at IS NULL AND report_id IS NOT NULL AND status = 'authorized'"
            ),
        ),
        Index(
            "uq_active_patient_grant",
            "patient_id",
            unique=True,
            postgresql_where=text(
                "revoked_at IS NULL AND report_id IS NULL AND status = 'authorized'"
            ),
        ),
        Index(
            "uq_prescription_patient_grant",
            "prescription_id",
            unique=True,
            postgresql_where=text("report_id IS NULL"),
        ),
        CheckConstraint("expires_at IS NULL OR expires_at > created_at", name="expiry"),
        CheckConstraint(
            "status IN ('pending', 'authorized', 'revoked', 'superseded')", name="status"
        ),
        CheckConstraint(
            "status <> 'pending' OR (approved_by IS NULL AND authorized_at IS NULL "
            "AND revoked_at IS NULL)",
            name="pending_fields",
        ),
        CheckConstraint("status <> 'authorized' OR approved_by IS NOT NULL", name="approved_actor"),
        CheckConstraint(
            "status NOT IN ('revoked', 'superseded') OR revoked_at IS NOT NULL",
            name="revoked_timestamp",
        ),
    )

    patient_id: Mapped[UUID]
    report_id: Mapped[UUID | None]
    prescription_id: Mapped[UUID] = mapped_column(index=True)
    created_by: Mapped[UUID | None]
    approved_by: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(24), server_default="authorized")
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[UUID | None]
    revocation_reason: Mapped[str | None] = mapped_column(String(256))
    superseded_by_prescription_id: Mapped[UUID | None]


class ReportReceipt(Record, Base):
    __tablename__ = "report_receipts"
    __table_args__ = (
        ForeignKeyConstraint(["report_id", "patient_id"], ["reports.id", "reports.patient_id"]),
        ForeignKeyConstraint(
            ["registration_id", "patient_id", "business_id", "sender_key"],
            [
                "registrations.id",
                "registrations.patient_id",
                "registrations.business_id",
                "registrations.sender_key",
            ],
        ),
        ForeignKeyConstraint(
            ["inbox_id", "business_id", "sender_key"],
            ["inbox.id", "inbox.business_id", "inbox.sender_key"],
        ),
        UniqueConstraint("report_id", "patient_id", "inbox_id"),
    )

    report_id: Mapped[UUID] = mapped_column(unique=True)
    patient_id: Mapped[UUID]
    registration_id: Mapped[UUID] = mapped_column(index=True)
    inbox_id: Mapped[UUID] = mapped_column(unique=True)
    business_id: Mapped[str] = mapped_column(String(128))
    sender_key: Mapped[str] = mapped_column(String(128))


class Delivery(Record, Base):
    """Pin the grant, original thread, idempotency key and dispatch state to the same report."""

    __tablename__ = "deliveries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["authorization_id", "patient_id"],
            ["authorizations.id", "authorizations.patient_id"],
        ),
        ForeignKeyConstraint(
            ["prescription_id", "patient_id"],
            ["prescriptions.id", "prescriptions.patient_id"],
            name="fk_deliveries_prescription_id_prescriptions",
        ),
        ForeignKeyConstraint(
            ["report_id", "patient_id", "inbox_id"],
            ["report_receipts.report_id", "report_receipts.patient_id", "report_receipts.inbox_id"],
        ),
        ForeignKeyConstraint(["outbox_id", "inbox_id"], ["outbox.id", "outbox.inbox_id"]),
        CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'SENT', 'FAILED', 'UNKNOWN')",
            name="status",
        ),
        CheckConstraint("attempts >= 0", name="attempts"),
        CheckConstraint(
            "reconciliation_outcome IS NULL OR "
            "reconciliation_outcome IN ('confirmed_sent', 'confirmed_not_sent')",
            name="reconciliation_outcome",
        ),
    )

    authorization_id: Mapped[UUID] = mapped_column(unique=True)
    report_id: Mapped[UUID] = mapped_column(unique=True)
    patient_id: Mapped[UUID]
    prescription_id: Mapped[UUID | None]
    registration_id: Mapped[UUID | None] = mapped_column(ForeignKey("registrations.id"))
    inbox_id: Mapped[UUID]
    outbox_id: Mapped[UUID] = mapped_column(unique=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    status: Mapped[str] = mapped_column(String(16), server_default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    provider_message_id: Mapped[str | None] = mapped_column(String(256), unique=True)
    failure_reason: Mapped[str | None] = mapped_column(String(64))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciled_by: Mapped[UUID | None]
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciliation_outcome: Mapped[str | None] = mapped_column(String(32))
    reconciliation_note: Mapped[str | None] = mapped_column(String(256))
