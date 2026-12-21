"""Deterministic medical WhatsApp document handler. Zero AI, zero LLM, zero semantic matching."""

import re
from pathlib import Path
from typing import Protocol

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.ingress import lock_key
from predylics.messaging.models import Inbox, Outbox
from predylics.messaging.processing import Apply, Sessions
from predylics.prescriptions.identity import IdentityError, normalize_e164, whatsapp_sender_id
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Patient,
    Prescription,
    Registration,
    Report,
    ReportReceipt,
)
from predylics.prescriptions.service import MedicalServiceError, active_business_id
from predylics.storage.pdf import PdfValidationError, ValidatedPdf, validate_pdf
from predylics.storage.store import DocumentStorage, StorageError, StoredObject
from predylics.whatsapp.events import Incoming

_SAFE_MEDIA_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class MediaFetchError(Exception):
    """Opaque media retrieval failure safe for audit logging."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


class MediaFetcher(Protocol):
    async def fetch_pdf(self, business_id: str, media_id: str) -> bytes: ...


class LocalMediaFetcher:
    """Offline development media loader reading <media_dir>/<media_id>.pdf safely."""

    def __init__(self, media_dir: Path, *, max_bytes: int) -> None:
        self._root = media_dir.resolve()
        self._max_bytes = max_bytes

    async def fetch_pdf(self, business_id: str, media_id: str) -> bytes:
        if not _SAFE_MEDIA_ID_RE.fullmatch(media_id) or ".." in media_id:
            raise MediaFetchError("unsafe_media_id")
        target = (self._root / f"{media_id}.pdf").resolve()
        if not target.is_relative_to(self._root) or target.is_symlink():
            raise MediaFetchError("unsafe_media_id")
        try:
            stat = target.stat()
        except FileNotFoundError:
            raise MediaFetchError("media_not_found") from None
        except OSError:
            raise MediaFetchError("media_fetch_failed") from None
        if stat.st_size > self._max_bytes:
            raise MediaFetchError("file_too_large")
        try:
            return target.read_bytes()
        except OSError:
            raise MediaFetchError("media_fetch_failed") from None


async def _classify_missing_grant(db: AsyncSession, patient_id: object, report_id: object) -> str:
    """Return a minimal reason code explaining why no active authorization matched."""
    latest = await db.scalar(
        select(Authorization)
        .where(
            Authorization.patient_id == patient_id,
            or_(Authorization.report_id == report_id, Authorization.report_id.is_(None)),
        )
        .order_by(Authorization.created_at.desc())
        .limit(1)
    )
    if latest is None:
        return "authorization_missing"
    if latest.status == "pending":
        return "authorization_pending"
    if latest.status == "superseded":
        return "authorization_superseded"
    if latest.status == "revoked" or latest.revoked_at is not None:
        return "authorization_revoked"
    if latest.expires_at is not None:
        return "authorization_expired"
    return "authorization_missing"


async def prepare_medical(
    event: Incoming,
    *,
    sessions: Sessions,
    config: Settings,
    fetcher: MediaFetcher | None,
    storage: DocumentStorage | None = None,
) -> Apply:
    """Verify sender identity before fetching media, validate PDF deterministically, then apply."""
    codec = Envelopes(config)
    sender_e164: str | None = None
    precheck_error: str | None = None

    if event.workflow != "prescriptions" or event.kind != "document":
        precheck_error = "unsupported_medical_message"
    else:
        try:
            sender_e164 = normalize_e164(event.sender, allow_bare_digits=True)
        except IdentityError as exc:
            precheck_error = exc.reason_code

    # Step 1: Verify active sender registration BEFORE fetching any external or staged media.
    if precheck_error is None:
        sender_key = codec.sender_key(event.business_id, event.sender)
        async with sessions() as db:
            try:
                current_business = await active_business_id(db, config)
            except MedicalServiceError as exc:
                precheck_error = exc.reason_code
            else:
                if event.business_id != current_business:
                    precheck_error = "business_number_mismatch"
                else:
                    reg = await db.scalar(
                        select(Registration).where(
                            Registration.business_id == event.business_id,
                            Registration.sender_key == sender_key,
                            Registration.revoked_at.is_(None),
                        )
                    )
                    if reg is None:
                        precheck_error = "unregistered_sender"

    # Step 2: Fetch, validate, and optionally store the incoming report PDF privately.
    validated: ValidatedPdf | None = None
    extracted_patient_id: str | None = None
    validation_error: str | None = None
    stored_report: StoredObject | None = None
    if precheck_error is None:
        if fetcher is None:
            validation_error = "media_fetcher_unconfigured"
        else:
            try:
                raw_pdf = await fetcher.fetch_pdf(event.business_id, event.content)
                validated = validate_pdf(
                    raw_pdf,
                    max_bytes=config.medical_pdf_max_bytes,
                    max_pages=config.medical_pdf_max_pages,
                )
                extracted_patient_id = validated.single_patient_id()
                if storage is not None:
                    stored_report = storage.store(raw_pdf, namespace="reports")
            except (MediaFetchError, PdfValidationError, StorageError) as exc:
                validation_error = exc.reason_code

    def _cleanup_report() -> None:
        if storage is not None and stored_report is not None:
            storage.delete(
                stored_report.object_key, stored_report.object_version, namespace="reports"
            )

    async def apply(db: AsyncSession, item: Inbox, envelopes: Envelopes) -> None:
        if precheck_error is not None:
            _cleanup_report()
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code=precheck_error,
                )
            )
            return

        # Re-check active business number and lock registration atomically inside the transaction.
        try:
            current_business = await active_business_id(db, config)
        except MedicalServiceError as exc:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code=exc.reason_code,
                )
            )
            return

        if item.business_id != current_business:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code="business_number_mismatch",
                )
            )
            return

        registration = await db.scalar(
            select(Registration)
            .where(
                Registration.business_id == item.business_id,
                Registration.sender_key == item.sender_key,
                Registration.revoked_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if registration is None:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code="unregistered_sender",
                )
            )
            return

        if registration.whatsapp_e164 is not None and (
            sender_e164 != registration.whatsapp_e164
            or envelopes.sender_key(
                registration.business_id, whatsapp_sender_id(registration.whatsapp_e164)
            )
            != item.sender_key
        ):
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code="sender_number_mismatch",
                    resource_id=registration.id,
                )
            )
            return

        patient = await db.get(Patient, registration.patient_id)
        if patient is None:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code="patient_not_found",
                )
            )
            return

        if validation_error is not None or validated is None or extracted_patient_id is None:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="report_validate",
                    outcome="rejected",
                    reason_code=validation_error or "invalid_report",
                    resource_id=patient.id,
                )
            )
            return

        # Step 3: Verify deterministic patient identifier match between PDF and registered patient.
        if extracted_patient_id != patient.patient_key:
            _cleanup_report()
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="identity_match",
                    outcome="rejected",
                    reason_code="patient_identifier_mismatch",
                    resource_id=patient.id,
                )
            )
            return

        db.add(
            AuditEvent(
                correlation_id=item.id,
                actor_role="system",
                action="identity_match",
                outcome="matched",
                resource_id=patient.id,
            )
        )

        # Serialize concurrent processing of identical report digests before touching reports.
        await lock_key(db, f"medical-report:{validated.sha256_hex}")

        report = await db.scalar(
            select(Report).where(Report.digest == validated.digest).with_for_update()
        )
        if report is not None and report.patient_id != patient.id:
            _cleanup_report()
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="dispatch_eligibility",
                    outcome="rejected",
                    reason_code="report_patient_mismatch",
                    resource_id=report.id,
                )
            )
            return

        if report is None:
            report = Report(
                patient_id=patient.id,
                digest=validated.digest,
                byte_size=validated.byte_size,
                extracted_patient_key=extracted_patient_id,
            )
            db.add(report)
            await db.flush()

        db.add(
            AuditEvent(
                correlation_id=item.id,
                actor_role="system",
                action="report_validate",
                outcome="accepted",
                resource_id=report.id,
            )
        )

        # Step 4: Suppress duplicate receipt or duplicate delivery for this report or inbox message.
        existing_receipt = await db.scalar(
            select(ReportReceipt.id).where(
                or_(ReportReceipt.report_id == report.id, ReportReceipt.inbox_id == item.id)
            )
        )
        if existing_receipt is not None:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="duplicate_suppression",
                    outcome="suppressed",
                    reason_code="duplicate_report_receipt",
                    resource_id=report.id,
                )
            )
            return

        # Step 5: Locate single active, explicitly authorized prescription for this patient.
        active_filter = (
            Authorization.patient_id == patient.id,
            Authorization.status == "authorized",
            Authorization.revoked_at.is_(None),
            or_(
                Authorization.expires_at.is_(None),
                Authorization.expires_at > func.clock_timestamp(),
            ),
        )
        authorization = await db.scalar(
            select(Authorization)
            .where(*active_filter, Authorization.report_id == report.id)
            .with_for_update()
        )
        if authorization is None:
            authorization = await db.scalar(
                select(Authorization)
                .where(*active_filter, Authorization.report_id.is_(None))
                .with_for_update()
            )
        if authorization is None:
            reason = await _classify_missing_grant(db, patient.id, report.id)
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="dispatch_eligibility",
                    outcome="rejected",
                    reason_code=reason,
                    resource_id=patient.id,
                )
            )
            return

        existing_delivery = await db.scalar(
            select(Delivery.id).where(
                or_(
                    Delivery.authorization_id == authorization.id,
                    Delivery.report_id == report.id,
                )
            )
        )
        if existing_delivery is not None:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="duplicate_suppression",
                    outcome="suppressed",
                    reason_code="authorization_already_delivered",
                    resource_id=existing_delivery,
                )
            )
            return

        prescription = await db.get(Prescription, authorization.prescription_id)
        if prescription is None or prescription.patient_id != patient.id:
            db.add(
                AuditEvent(
                    correlation_id=item.id,
                    actor_role="system",
                    action="dispatch_eligibility",
                    outcome="rejected",
                    reason_code="prescription_patient_mismatch",
                    resource_id=authorization.id,
                )
            )
            return

        # Step 6: Atomically record ReportReceipt, Outbox intent and PENDING Delivery.
        receipt = ReportReceipt(
            report_id=report.id,
            patient_id=patient.id,
            registration_id=registration.id,
            inbox_id=item.id,
            business_id=item.business_id,
            sender_key=item.sender_key,
        )
        intent = Outbox(inbox_id=item.id, action_key=f"release:{report.id}")
        db.add_all([receipt, intent])
        await db.flush()

        idempotency_key = f"delivery:{patient.id}:{report.id}:{authorization.id}"
        delivery = Delivery(
            authorization_id=authorization.id,
            patient_id=patient.id,
            prescription_id=prescription.id,
            registration_id=registration.id,
            report_id=report.id,
            inbox_id=item.id,
            outbox_id=intent.id,
            idempotency_key=idempotency_key,
            status="PENDING",
        )
        db.add(delivery)
        await db.flush()
        db.add(
            AuditEvent(
                correlation_id=item.id,
                actor_role="system",
                action="dispatch_eligibility",
                outcome="queued",
                resource_id=delivery.id,
                version=prescription.version,
            )
        )

    return apply
