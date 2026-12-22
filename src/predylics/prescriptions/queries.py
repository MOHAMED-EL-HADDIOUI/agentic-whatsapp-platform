"""Bounded, N+1-free read queries for medical configuration, patients, prescriptions, and audit.

Layer 4 data-access module separating read query construction from FastAPI route handlers.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    MedicalConfig,
    Patient,
    Prescription,
    Registration,
)


@dataclass(frozen=True, slots=True)
class PatientWithRegistrationRow:
    patient_id: UUID
    patient_key: str
    registration_id: UUID | None
    whatsapp_e164: str | None
    business_id: str | None
    active: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PrescriptionWithAuthRow:
    prescription_id: UUID
    patient_id: UUID
    patient_key: str
    version: int
    digest: bytes
    byte_size: int | None
    uploaded_by: UUID | None
    authorization_id: UUID | None
    authorization_status: str | None
    approved_by: UUID | None
    authorized_at: datetime | None
    revoked_at: datetime | None
    revocation_reason: str | None
    superseded_by_prescription_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PatientHistoryData:
    patient: Patient
    prescriptions: list[PrescriptionWithAuthRow]
    deliveries: list[Delivery]


async def get_active_medical_config(db: AsyncSession) -> MedicalConfig | None:
    """Return the active versioned MedicalConfig row if configured in the database."""
    return await db.scalar(select(MedicalConfig).where(MedicalConfig.active.is_(True)))


async def get_active_configured_business_id(db: AsyncSession) -> str | None:
    """Return only the active DB-configured medical WhatsApp business phone ID, if any."""
    return await db.scalar(select(MedicalConfig.business_id).where(MedicalConfig.active.is_(True)))


async def get_patient_by_id(db: AsyncSession, patient_id: UUID) -> Patient | None:
    return await db.get(Patient, patient_id)


async def list_patients_with_registration(
    db: AsyncSession, *, limit: int = 200
) -> list[PatientWithRegistrationRow]:
    """Fetch patients with their latest active registration in one query (zero N+1)."""
    latest_reg = (
        select(Registration)
        .where(Registration.revoked_at.is_(None))
        .distinct(Registration.patient_id)
        .order_by(Registration.patient_id, Registration.created_at.desc())
        .subquery("latest_active_reg")
    )
    query = (
        select(
            Patient.id,
            Patient.patient_key,
            Patient.created_at,
            latest_reg.c.id.label("registration_id"),
            latest_reg.c.whatsapp_e164,
            latest_reg.c.business_id,
        )
        .outerjoin(latest_reg, latest_reg.c.patient_id == Patient.id)
        .order_by(Patient.created_at)
        .limit(limit)
    )
    rows = (await db.execute(query)).all()
    return [
        PatientWithRegistrationRow(
            patient_id=row.id,
            patient_key=row.patient_key,
            registration_id=row.registration_id,
            whatsapp_e164=row.whatsapp_e164,
            business_id=row.business_id,
            active=row.registration_id is not None,
            created_at=row.created_at,
        )
        for row in rows
    ]


async def list_prescriptions_with_authorization(
    db: AsyncSession,
    *,
    patient_id: UUID | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[PrescriptionWithAuthRow]:
    """Fetch prescriptions with their latest authorization in one SQL query (zero N+1)."""
    latest_auth = (
        select(Authorization)
        .distinct(Authorization.prescription_id)
        .order_by(Authorization.prescription_id, Authorization.created_at.desc())
        .subquery("latest_prescription_auth")
    )
    query = (
        select(
            Prescription,
            Patient.patient_key,
            latest_auth.c.id.label("authorization_id"),
            latest_auth.c.status.label("authorization_status"),
            latest_auth.c.approved_by,
            latest_auth.c.authorized_at,
            latest_auth.c.revoked_at,
            latest_auth.c.revocation_reason,
            latest_auth.c.superseded_by_prescription_id,
        )
        .join(Patient, Patient.id == Prescription.patient_id)
        .outerjoin(latest_auth, latest_auth.c.prescription_id == Prescription.id)
        .order_by(Prescription.created_at.desc())
    )
    if patient_id is not None:
        query = query.where(Prescription.patient_id == patient_id)
    if status is not None:
        query = query.where(latest_auth.c.status == status)
    query = query.limit(limit)

    rows = (await db.execute(query)).all()
    return [
        PrescriptionWithAuthRow(
            prescription_id=row.Prescription.id,
            patient_id=row.Prescription.patient_id,
            patient_key=row.patient_key,
            version=row.Prescription.version,
            digest=row.Prescription.digest,
            byte_size=row.Prescription.byte_size,
            uploaded_by=row.Prescription.uploaded_by,
            authorization_id=row.authorization_id,
            authorization_status=row.authorization_status,
            approved_by=row.approved_by,
            authorized_at=row.authorized_at,
            revoked_at=row.revoked_at,
            revocation_reason=row.revocation_reason,
            superseded_by_prescription_id=row.superseded_by_prescription_id,
            created_at=row.Prescription.created_at,
        )
        for row in rows
    ]


async def get_patient_history_records(
    db: AsyncSession, patient_id: UUID, *, limit: int = 200
) -> PatientHistoryData | None:
    """Load patient, versioned prescriptions with latest auth (single join), and deliveries."""
    patient = await db.get(Patient, patient_id)
    if patient is None:
        return None
    latest_auth = (
        select(Authorization)
        .distinct(Authorization.prescription_id)
        .order_by(Authorization.prescription_id, Authorization.created_at.desc())
        .subquery("latest_patient_prescription_auth")
    )
    pres_query = (
        select(
            Prescription,
            latest_auth.c.id.label("authorization_id"),
            latest_auth.c.status.label("authorization_status"),
            latest_auth.c.approved_by,
            latest_auth.c.authorized_at,
            latest_auth.c.revoked_at,
            latest_auth.c.revocation_reason,
            latest_auth.c.superseded_by_prescription_id,
        )
        .outerjoin(latest_auth, latest_auth.c.prescription_id == Prescription.id)
        .where(Prescription.patient_id == patient_id)
        .order_by(Prescription.version)
        .limit(limit)
    )
    pres_rows = (await db.execute(pres_query)).all()
    prescriptions = [
        PrescriptionWithAuthRow(
            prescription_id=row.Prescription.id,
            patient_id=row.Prescription.patient_id,
            patient_key=patient.patient_key,
            version=row.Prescription.version,
            digest=row.Prescription.digest,
            byte_size=row.Prescription.byte_size,
            uploaded_by=row.Prescription.uploaded_by,
            authorization_id=row.authorization_id,
            authorization_status=row.authorization_status,
            approved_by=row.approved_by,
            authorized_at=row.authorized_at,
            revoked_at=row.revoked_at,
            revocation_reason=row.revocation_reason,
            superseded_by_prescription_id=row.superseded_by_prescription_id,
            created_at=row.Prescription.created_at,
        )
        for row in pres_rows
    ]
    deliveries = list(
        (
            await db.scalars(
                select(Delivery)
                .where(Delivery.patient_id == patient_id)
                .order_by(Delivery.created_at.desc())
                .limit(limit)
            )
        ).all()
    )
    return PatientHistoryData(
        patient=patient,
        prescriptions=prescriptions,
        deliveries=deliveries,
    )


async def list_deliveries_records(
    db: AsyncSession,
    *,
    patient_id: UUID | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[Delivery]:
    query = select(Delivery).order_by(Delivery.created_at.desc()).limit(limit)
    if patient_id is not None:
        query = query.where(Delivery.patient_id == patient_id)
    if status is not None:
        query = query.where(Delivery.status == status)
    return list((await db.scalars(query)).all())


async def list_audit_records(
    db: AsyncSession,
    *,
    correlation_id: UUID | None = None,
    action: str | None = None,
    limit: int = 100,
) -> list[AuditEvent]:
    query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
    if correlation_id is not None:
        query = query.where(AuditEvent.correlation_id == correlation_id)
    if action is not None:
        query = query.where(AuditEvent.action == action)
    return list((await db.scalars(query)).all())
