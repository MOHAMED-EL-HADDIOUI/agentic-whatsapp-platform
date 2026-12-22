"""Doctor-controlled patient registration, prescription lifecycle, authorization and audit.

Deterministic application logic only. No LLM, AI agent, embeddings or public document access.
"""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.models import Outbox
from predylics.prescriptions.identity import (
    IdentityError,
    normalize_business_id,
    normalize_e164,
    normalize_patient_key,
    whatsapp_sender_id,
)
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    MedicalConfig,
    Patient,
    Prescription,
    Registration,
    Report,
)
from predylics.storage.pdf import PdfValidationError, validate_pdf
from predylics.storage.store import DocumentStorage, StorageError


class MedicalServiceError(Exception):
    """Domain error carrying a safe machine-readable code and HTTP status."""

    def __init__(self, reason_code: str, status_code: int = 400) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.status_code = status_code


async def active_business_id(db: AsyncSession, settings: Settings) -> str:
    """Return the active doctor-configured WhatsApp business phone ID, or fallback to settings."""
    configured = await db.scalar(
        select(MedicalConfig.business_id).where(MedicalConfig.active.is_(True))
    )
    business_id = configured or settings.effective_medical_phone_id
    if not business_id:
        raise MedicalServiceError("medical_number_unconfigured", 400)
    return business_id


async def update_business_number(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    new_business_id: str,
    reason: str | None = None,
) -> MedicalConfig:
    """Change the active medical WhatsApp business phone ID and revoke stale bindings."""
    try:
        cleaned = normalize_business_id(new_business_id)
    except IdentityError as exc:
        raise MedicalServiceError(exc.reason_code, 400) from None

    current = await db.scalar(
        select(MedicalConfig).where(MedicalConfig.active.is_(True)).with_for_update()
    )
    max_version = await db.scalar(select(func.coalesce(func.max(MedicalConfig.version), 0))) or 0
    if current is not None:
        current.active = False
        await db.flush()

    now = datetime.now(UTC)
    stale_regs = (
        await db.scalars(
            select(Registration)
            .where(Registration.revoked_at.is_(None), Registration.business_id != cleaned)
            .with_for_update()
        )
    ).all()
    for reg in stale_regs:
        reg.revoked_at = now
        reg.revoked_by = doctor_id
        reg.revocation_reason = reason or "business_number_changed"

    updated = MedicalConfig(
        business_id=cleaned,
        doctor_contact_e164=current.doctor_contact_e164 if current is not None else None,
        updated_by=doctor_id,
        version=max_version + 1,
        active=True,
    )
    db.add(updated)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=updated.id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="medical_number_update",
            outcome="updated",
            resource_id=updated.id,
            version=updated.version,
        )
    )
    return updated


async def update_doctor_contact(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    contact_number: str | None,
    settings: Settings,
) -> MedicalConfig:
    """Update the doctor's E.164 contact number without altering Meta business ID bindings."""
    cleaned_contact: str | None = None
    if contact_number is not None and contact_number.strip():
        try:
            cleaned_contact = normalize_e164(contact_number)
        except IdentityError as exc:
            raise MedicalServiceError(exc.reason_code, 400) from None

    current = await db.scalar(
        select(MedicalConfig).where(MedicalConfig.active.is_(True)).with_for_update()
    )
    business_id = (
        current.business_id if current is not None else settings.effective_medical_phone_id
    )
    if not business_id:
        raise MedicalServiceError("medical_number_unconfigured", 400)
    max_version = await db.scalar(select(func.coalesce(func.max(MedicalConfig.version), 0))) or 0
    if current is not None:
        current.active = False
        await db.flush()

    updated = MedicalConfig(
        business_id=business_id,
        doctor_contact_e164=cleaned_contact,
        updated_by=doctor_id,
        version=max_version + 1,
        active=True,
    )
    db.add(updated)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=updated.id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="doctor_contact_update",
            outcome="updated",
            resource_id=updated.id,
            version=updated.version,
        )
    )
    return updated


async def register_patient(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    patient_key: str,
    whatsapp_number: str,
    codec: Envelopes,
    settings: Settings,
) -> tuple[Patient, Registration]:
    """Explicitly register a patient with a clinical identifier and normalized E.164 WhatsApp."""
    try:
        normalized_key = normalize_patient_key(patient_key)
        e164 = normalize_e164(whatsapp_number)
    except IdentityError as exc:
        raise MedicalServiceError(exc.reason_code, 400) from None

    business_id = await active_business_id(db, settings)
    sender_key = codec.sender_key(business_id, whatsapp_sender_id(e164))

    existing_patient = await db.scalar(select(Patient).where(Patient.patient_key == normalized_key))
    if existing_patient is not None:
        raise MedicalServiceError("patient_already_exists", 409)

    duplicate_phone = await db.scalar(
        select(Registration.id).where(
            Registration.revoked_at.is_(None),
            (Registration.whatsapp_e164 == e164)
            | ((Registration.business_id == business_id) & (Registration.sender_key == sender_key)),
        )
    )
    if duplicate_phone is not None:
        raise MedicalServiceError("duplicate_whatsapp_number", 409)

    patient = Patient(patient_key=normalized_key)
    db.add(patient)
    await db.flush()

    registration = Registration(
        patient_id=patient.id,
        business_id=business_id,
        sender_key=sender_key,
        whatsapp_e164=e164,
        verified_by=doctor_id,
    )
    db.add(registration)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=patient.id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="patient_register",
            outcome="registered",
            resource_id=registration.id,
        )
    )
    return patient, registration


async def update_patient_whatsapp(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    patient_id: UUID,
    new_whatsapp_number: str,
    reason: str,
    codec: Envelopes,
    settings: Settings,
) -> Registration:
    """Revoke any current registration for the patient and bind a new normalized E.164 number."""
    patient = await db.get(Patient, patient_id)
    if patient is None:
        raise MedicalServiceError("patient_not_found", 404)
    try:
        e164 = normalize_e164(new_whatsapp_number)
    except IdentityError as exc:
        raise MedicalServiceError(exc.reason_code, 400) from None

    business_id = await active_business_id(db, settings)
    sender_key = codec.sender_key(business_id, whatsapp_sender_id(e164))

    active_other = await db.scalar(
        select(Registration.id).where(
            Registration.revoked_at.is_(None),
            Registration.patient_id != patient_id,
            (Registration.whatsapp_e164 == e164)
            | ((Registration.business_id == business_id) & (Registration.sender_key == sender_key)),
        )
    )
    if active_other is not None:
        raise MedicalServiceError("duplicate_whatsapp_number", 409)

    now = datetime.now(UTC)
    existing_regs = (
        await db.scalars(
            select(Registration)
            .where(Registration.patient_id == patient_id, Registration.revoked_at.is_(None))
            .with_for_update()
        )
    ).all()
    for reg in existing_regs:
        reg.revoked_at = now
        reg.revoked_by = doctor_id
        reg.revocation_reason = reason.strip() or "number_changed"
    await db.flush()

    new_reg = Registration(
        patient_id=patient_id,
        business_id=business_id,
        sender_key=sender_key,
        whatsapp_e164=e164,
        verified_by=doctor_id,
    )
    db.add(new_reg)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=patient_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="patient_number_change",
            outcome="updated",
            resource_id=new_reg.id,
        )
    )
    return new_reg


async def revoke_patient_registration(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    patient_id: UUID,
    reason: str,
) -> Registration:
    """Revoke the patient's active WhatsApp registration."""
    reg = await db.scalar(
        select(Registration)
        .where(Registration.patient_id == patient_id, Registration.revoked_at.is_(None))
        .with_for_update()
    )
    if reg is None:
        raise MedicalServiceError("active_registration_not_found", 404)
    reg.revoked_at = datetime.now(UTC)
    reg.revoked_by = doctor_id
    reg.revocation_reason = reason.strip() or "revoked_by_doctor"
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=patient_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="patient_registration_revoke",
            outcome="revoked",
            reason_code="revoked",
            resource_id=reg.id,
        )
    )
    return reg


async def upload_prescription(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    patient_id: UUID,
    pdf_bytes: bytes,
    filename: str | None,
    storage: DocumentStorage,
    settings: Settings,
    replace_existing: bool = False,
    replace_reason: str | None = None,
    expires_at: datetime | None = None,
) -> tuple[Prescription, Authorization]:
    """Validate, fingerprint, privately store a prescription PDF and create a PENDING grant."""
    patient = await db.get(Patient, patient_id)
    if patient is None:
        raise MedicalServiceError("patient_not_found", 404)

    try:
        validated = validate_pdf(
            pdf_bytes,
            max_bytes=settings.medical_pdf_max_bytes,
            max_pages=settings.medical_pdf_max_pages,
            filename=filename,
        )
        extracted_id = validated.single_patient_id()
    except PdfValidationError as exc:
        db.add(
            AuditEvent(
                correlation_id=patient_id,
                actor_id=doctor_id,
                actor_role="doctor",
                action="prescription_upload",
                outcome="rejected",
                reason_code=exc.reason_code,
            )
        )
        await db.flush()
        raise MedicalServiceError(exc.reason_code, 400) from None

    if extracted_id != patient.patient_key:
        db.add(
            AuditEvent(
                correlation_id=patient_id,
                actor_id=doctor_id,
                actor_role="doctor",
                action="prescription_upload",
                outcome="rejected",
                reason_code="patient_identifier_mismatch",
            )
        )
        await db.flush()
        raise MedicalServiceError("patient_identifier_mismatch", 400)

    if expires_at is not None and expires_at <= datetime.now(UTC):
        raise MedicalServiceError("invalid_expiry", 400)

    duplicate = await db.scalar(
        select(Prescription.id).where(Prescription.digest == validated.digest)
    )
    if duplicate is not None:
        db.add(
            AuditEvent(
                correlation_id=patient_id,
                actor_id=doctor_id,
                actor_role="doctor",
                action="prescription_upload",
                outcome="rejected",
                reason_code="duplicate_document_fingerprint",
                resource_id=duplicate,
            )
        )
        await db.flush()
        raise MedicalServiceError("duplicate_document_fingerprint", 409)

    try:
        stored = storage.store(pdf_bytes, namespace="prescriptions")
    except StorageError as exc:
        raise MedicalServiceError(exc.reason_code, 500) from None

    try:
        # Lock patient row to serialize version numbering per patient.
        await db.scalar(select(Patient.id).where(Patient.id == patient_id).with_for_update())
        max_ver = (
            await db.scalar(
                select(func.coalesce(func.max(Prescription.version), 0)).where(
                    Prescription.patient_id == patient_id
                )
            )
            or 0
        )
        prescription = Prescription(
            patient_id=patient_id,
            version=max_ver + 1,
            object_key=stored.object_key,
            object_version=stored.object_version,
            digest=stored.digest,
            uploaded_by=doctor_id,
            byte_size=stored.byte_size,
        )
        db.add(prescription)
        await db.flush()

        if replace_existing:
            now = datetime.now(UTC)
            previous_grants = (
                await db.scalars(
                    select(Authorization)
                    .where(
                        Authorization.patient_id == patient_id,
                        Authorization.report_id.is_(None),
                        Authorization.revoked_at.is_(None),
                        Authorization.status.in_(("pending", "authorized")),
                    )
                    .with_for_update()
                )
            ).all()
            for old in previous_grants:
                old.status = "superseded"
                old.revoked_at = now
                old.revoked_by = doctor_id
                old.revocation_reason = (replace_reason or "superseded_by_new_version").strip()
                old.superseded_by_prescription_id = prescription.id
                db.add(
                    AuditEvent(
                        correlation_id=patient_id,
                        actor_id=doctor_id,
                        actor_role="doctor",
                        action="authorization_supersede",
                        outcome="superseded",
                        resource_id=old.id,
                    )
                )
            await db.flush()

        # Uploaded prescriptions always start PENDING; authorization must be explicit.
        auth = Authorization(
            patient_id=patient_id,
            report_id=None,
            prescription_id=prescription.id,
            created_by=doctor_id,
            approved_by=None,
            status="pending",
            authorized_at=None,
            expires_at=expires_at,
        )
        db.add(auth)
        await db.flush()
        db.add(
            AuditEvent(
                correlation_id=patient_id,
                actor_id=doctor_id,
                actor_role="doctor",
                action="prescription_upload",
                outcome="stored",
                resource_id=prescription.id,
                version=prescription.version,
            )
        )
        return prescription, auth
    except Exception:
        storage.delete(stored.object_key, stored.object_version, namespace="prescriptions")
        raise


async def authorize_prescription(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    authorization_id: UUID,
    supersede_existing: bool = False,
) -> Authorization:
    """Explicitly authorize a pending prescription for automatic delivery."""
    auth = await db.scalar(
        select(Authorization).where(Authorization.id == authorization_id).with_for_update()
    )
    if auth is None:
        raise MedicalServiceError("authorization_not_found", 404)
    if auth.status != "pending" or auth.revoked_at is not None:
        raise MedicalServiceError("authorization_not_pending", 409)

    prescription = await db.get(Prescription, auth.prescription_id)
    if prescription is None or prescription.patient_id != auth.patient_id:
        raise MedicalServiceError("prescription_patient_mismatch", 409)

    existing_active = await db.scalar(
        select(Authorization)
        .where(
            Authorization.patient_id == auth.patient_id,
            Authorization.report_id.is_(None),
            Authorization.status == "authorized",
            Authorization.revoked_at.is_(None),
            Authorization.id != auth.id,
        )
        .with_for_update()
    )
    now = datetime.now(UTC)
    if existing_active is not None:
        if not supersede_existing:
            raise MedicalServiceError("active_authorization_exists", 409)
        existing_active.status = "superseded"
        existing_active.revoked_at = now
        existing_active.revoked_by = doctor_id
        existing_active.revocation_reason = "superseded_by_new_authorization"
        existing_active.superseded_by_prescription_id = auth.prescription_id
        db.add(
            AuditEvent(
                correlation_id=auth.patient_id,
                actor_id=doctor_id,
                actor_role="doctor",
                action="authorization_supersede",
                outcome="superseded",
                resource_id=existing_active.id,
            )
        )
        await db.flush()

    auth.status = "authorized"
    auth.approved_by = doctor_id
    auth.authorized_at = now
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=auth.patient_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="authorization_approve",
            outcome="authorized",
            resource_id=auth.id,
            version=prescription.version,
        )
    )
    return auth


async def revoke_authorization(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    authorization_id: UUID,
    reason: str,
) -> Authorization:
    """Explicitly revoke a pending or authorized prescription grant."""
    auth = await db.scalar(
        select(Authorization).where(Authorization.id == authorization_id).with_for_update()
    )
    if auth is None:
        raise MedicalServiceError("authorization_not_found", 404)
    if auth.revoked_at is not None or auth.status in ("revoked", "superseded"):
        raise MedicalServiceError("already_revoked", 409)

    cleaned_reason = reason.strip()
    if not cleaned_reason:
        raise MedicalServiceError("revocation_reason_required", 400)

    auth.status = "revoked"
    auth.revoked_at = datetime.now(UTC)
    auth.revoked_by = doctor_id
    auth.revocation_reason = cleaned_reason[:256]
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=auth.patient_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="authorization_revoke",
            outcome="revoked",
            reason_code="revoked",
            resource_id=auth.id,
        )
    )
    return auth


async def enroll_expected_report(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    patient_id: UUID,
    report_digest: bytes,
    byte_size: int | None = None,
    extracted_patient_key: str | None = None,
) -> Report:
    """Optionally pre-enroll a known report SHA-256 fingerprint for a specific patient."""
    patient = await db.get(Patient, patient_id)
    if patient is None:
        raise MedicalServiceError("patient_not_found", 404)
    if len(report_digest) != 32:
        raise MedicalServiceError("invalid_digest", 400)
    existing = await db.scalar(select(Report).where(Report.digest == report_digest))
    if existing is not None:
        raise MedicalServiceError("duplicate_document_fingerprint", 409)
    report = Report(
        patient_id=patient_id,
        digest=report_digest,
        byte_size=byte_size,
        extracted_patient_key=extracted_patient_key,
    )
    db.add(report)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=patient_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="report_enroll",
            outcome="enrolled",
            resource_id=report.id,
        )
    )
    return report


async def reconcile_delivery(
    db: AsyncSession,
    *,
    doctor_id: UUID,
    delivery_id: UUID,
    outcome: Literal["confirmed_sent", "confirmed_not_sent"],
    note: str | None = None,
    provider_message_id: str | None = None,
) -> Delivery:
    """Manually reconcile a delivery stuck in UNKNOWN state after an ambiguous provider timeout."""
    delivery = await db.scalar(select(Delivery).where(Delivery.id == delivery_id).with_for_update())
    if delivery is None:
        raise MedicalServiceError("delivery_not_found", 404)
    if delivery.status != "UNKNOWN":
        raise MedicalServiceError("delivery_not_unknown", 409)

    outbox = await db.get(Outbox, delivery.outbox_id, with_for_update=True)
    now = datetime.now(UTC)
    delivery.reconciled_by = doctor_id
    delivery.reconciled_at = now
    delivery.reconciliation_outcome = outcome
    delivery.reconciliation_note = note.strip()[:256] if note else None

    if outcome == "confirmed_sent":
        delivery.status = "SENT"
        delivery.sent_at = now
        if provider_message_id:
            delivery.provider_message_id = provider_message_id.strip()
        if outbox is not None:
            outbox.state = "delivered"
            if provider_message_id and not outbox.provider_message_id:
                outbox.provider_message_id = provider_message_id.strip()
    else:
        delivery.status = "FAILED"
        delivery.failure_reason = "reconciled_not_sent"
        if outbox is not None:
            outbox.state = "failed"

    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=delivery.inbox_id,
            actor_id=doctor_id,
            actor_role="doctor",
            action="delivery_reconcile",
            outcome=outcome,
            resource_id=delivery.id,
        )
    )
    return delivery
