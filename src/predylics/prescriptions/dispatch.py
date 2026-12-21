"""Revalidating medical document dispatcher with idempotency and UNKNOWN-state safety.

Revalidates sender registration, report ownership, prescription ownership, explicit authorization,
revocation/supersession status, stored-byte SHA-256 integrity and duplicate protection immediately
before every provider send. Never auto-retries an ambiguous/timed-out send.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.messaging.dispatch import NotSent
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.ingress import lock_key, reconcile
from predylics.messaging.models import Inbox, Outbox
from predylics.messaging.processing import Sessions, backoff
from predylics.prescriptions.identity import whatsapp_sender_id
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Prescription,
    Registration,
    Report,
)
from predylics.prescriptions.service import MedicalServiceError, active_business_id
from predylics.storage.store import DocumentStorage, StorageError


@dataclass(frozen=True, slots=True)
class DocumentDispatch:
    delivery_id: UUID
    inbox_id: UUID
    action_key: str
    business_id: str
    recipient_e164: str = field(repr=False)
    recipient_whatsapp_id: str = field(repr=False)
    document_bytes: bytes = field(repr=False)
    document_sha256: str
    filename: str = "prescription.pdf"


class DocumentTransport(Protocol):
    async def send_document(self, dispatch: DocumentDispatch) -> str: ...


@dataclass(frozen=True, slots=True)
class RecordedDocumentSend:
    delivery_id: UUID
    business_id: str
    recipient_whatsapp_id: str
    document_sha256: str
    provider_message_id: str


class RecordingDocumentTransport:
    """Offline simulator. Records opaque send evidence without making external API calls."""

    def __init__(self) -> None:
        self.sent: list[RecordedDocumentSend] = []

    async def send_document(self, dispatch: DocumentDispatch) -> str:
        provider_id = f"fake-doc-{uuid4()}"
        self.sent.append(
            RecordedDocumentSend(
                delivery_id=dispatch.delivery_id,
                business_id=dispatch.business_id,
                recipient_whatsapp_id=dispatch.recipient_whatsapp_id,
                document_sha256=dispatch.document_sha256,
                provider_message_id=provider_id,
            )
        )
        return provider_id


def _medical_audit(
    inbox_id: UUID,
    action: str,
    outcome: str,
    *,
    reason_code: str | None = None,
    resource_id: UUID | None = None,
    version: int | None = None,
) -> AuditEvent:
    return AuditEvent(
        correlation_id=inbox_id,
        actor_role="worker",
        action=action,
        outcome=outcome,
        reason_code=reason_code,
        resource_id=resource_id,
        version=version,
    )


async def _revalidate_for_dispatch(
    db: AsyncSession,
    *,
    delivery: Delivery,
    source_inbox: Inbox,
    config: Settings,
    codec: Envelopes,
    storage: DocumentStorage,
) -> tuple[DocumentDispatch | None, str | None, int | None]:
    """Revalidate all 7 security invariants under lock immediately before dispatch."""
    try:
        current_business = await active_business_id(db, config)
    except MedicalServiceError as exc:
        return None, exc.reason_code, None

    if source_inbox.workflow != "prescriptions" or source_inbox.business_id != current_business:
        return None, "business_number_mismatch", None

    # 1 & 6: Incoming sender is still registered, unrevoked, and matches destination number.
    reg_query = select(Registration).where(
        Registration.patient_id == delivery.patient_id,
        Registration.business_id == source_inbox.business_id,
        Registration.sender_key == source_inbox.sender_key,
        Registration.revoked_at.is_(None),
    )
    if delivery.registration_id is not None:
        reg_query = reg_query.where(Registration.id == delivery.registration_id)
    registration = await db.scalar(reg_query.with_for_update())
    if registration is None or not registration.whatsapp_e164:
        return None, "registration_revoked_or_missing", None

    recipient_wa_id = whatsapp_sender_id(registration.whatsapp_e164)
    if codec.sender_key(registration.business_id, recipient_wa_id) != source_inbox.sender_key:
        return None, "destination_number_mismatch", None

    # 2: Report belongs to that patient.
    report = await db.get(Report, delivery.report_id)
    if report is None or report.patient_id != delivery.patient_id:
        return None, "report_patient_mismatch", None

    # 4 & 5: Prescription remains explicitly authorized, not revoked, not superseded, not expired.
    authorization = await db.scalar(
        select(Authorization).where(Authorization.id == delivery.authorization_id).with_for_update()
    )
    if authorization is None or authorization.patient_id != delivery.patient_id:
        return None, "authorization_missing", None
    if authorization.status == "superseded":
        return None, "authorization_superseded", None
    if authorization.status == "revoked" or authorization.revoked_at is not None:
        return None, "authorization_revoked", None
    if authorization.status != "authorized":
        return None, "authorization_not_authorized", None
    if authorization.expires_at is not None and authorization.expires_at <= datetime.now(UTC):
        return None, "authorization_expired", None
    if authorization.report_id is not None and authorization.report_id != delivery.report_id:
        return None, "authorization_report_mismatch", None

    # 3: Prescription belongs to that same patient.
    prescription = await db.get(Prescription, authorization.prescription_id)
    if (
        prescription is None
        or prescription.patient_id != delivery.patient_id
        or (delivery.prescription_id is not None and delivery.prescription_id != prescription.id)
    ):
        return None, "prescription_patient_mismatch", None

    # 7: No equivalent delivery already completed or in progress.
    competing = await db.scalar(
        select(Delivery.id).where(
            Delivery.id != delivery.id,
            Delivery.patient_id == delivery.patient_id,
            or_(
                Delivery.report_id == delivery.report_id,
                Delivery.authorization_id == delivery.authorization_id,
            ),
            Delivery.status.in_(("PROCESSING", "SENT", "UNKNOWN")),
        )
    )
    if competing is not None:
        return None, "duplicate_delivery_active", None

    # Verify stored prescription bytes against persisted SHA-256 digest.
    try:
        pdf_bytes = storage.read_verified(
            prescription.object_key,
            prescription.object_version,
            prescription.digest,
            namespace="prescriptions",
        )
    except StorageError as exc:
        return None, exc.reason_code, None

    payload = DocumentDispatch(
        delivery_id=delivery.id,
        inbox_id=source_inbox.id,
        action_key=f"release:{delivery.report_id}",
        business_id=source_inbox.business_id,
        recipient_e164=registration.whatsapp_e164,
        recipient_whatsapp_id=recipient_wa_id,
        document_bytes=pdf_bytes,
        document_sha256=prescription.digest.hex(),
    )
    return payload, None, prescription.version


async def dispatch_one_medical(
    sessions: Sessions,
    config: Settings,
    storage: DocumentStorage,
    transport: DocumentTransport,
) -> bool:
    """Claim, revalidate, and dispatch one pending medical prescription delivery."""
    codec = Envelopes(config)
    payload: DocumentDispatch | None = None
    delivery_id: UUID | None = None
    outbox_id: UUID | None = None
    inbox_id: UUID | None = None
    expected_attempts = 0
    business_id = ""

    async with sessions.begin() as db:
        # Step 1: Any expired in-flight medical send becomes UNKNOWN and is never retried.
        expired_row = (
            await db.execute(
                select(Outbox, Delivery)
                .join(Delivery, Delivery.outbox_id == Outbox.id)
                .where(Outbox.state == "dispatching", Outbox.dispatch_until <= func.now())
                .limit(1)
                .with_for_update(of=(Outbox, Delivery), skip_locked=True)
            )
        ).first()
        if expired_row is not None:
            expired_outbox, expired_delivery = expired_row
            expired_outbox.state = "unknown"
            expired_outbox.dispatch_until = expired_outbox.encrypted_payload = None
            expired_delivery.status = "UNKNOWN"
            expired_delivery.failure_reason = "dispatch_lease_expired"
            db.add(
                _medical_audit(
                    expired_delivery.inbox_id,
                    "medical_dispatch",
                    "unknown",
                    reason_code="dispatch_lease_expired",
                    resource_id=expired_delivery.id,
                )
            )
            return True

        # Step 2: Claim the oldest unblocked PENDING medical delivery.
        earlier, source = aliased(Outbox), aliased(Inbox)
        blocked = exists().where(
            source.id == earlier.inbox_id,
            source.business_id == Inbox.business_id,
            source.sender_key == Inbox.sender_key,
            earlier.ordinal < Outbox.ordinal,
            earlier.state.in_(("pending", "dispatching", "unknown")),
        )
        row = (
            await db.execute(
                select(Delivery, Outbox, Inbox)
                .join(Outbox, Delivery.outbox_id == Outbox.id)
                .join(Inbox, Delivery.inbox_id == Inbox.id)
                .where(
                    Inbox.workflow == "prescriptions",
                    Delivery.status == "PENDING",
                    Outbox.state == "pending",
                    Outbox.next_attempt_at <= func.now(),
                    ~blocked,
                )
                .order_by(Outbox.ordinal)
                .limit(1)
                .with_for_update(of=(Delivery, Outbox), skip_locked=True)
            )
        ).first()
        if row is None:
            return False

        delivery, outbox, source_inbox = row
        payload, block_reason, version = await _revalidate_for_dispatch(
            db,
            delivery=delivery,
            source_inbox=source_inbox,
            config=config,
            codec=codec,
            storage=storage,
        )
        if payload is None:
            delivery.status = "FAILED"
            delivery.failure_reason = block_reason or "revalidation_failed"
            outbox.state = "failed"
            outbox.dispatch_until = outbox.encrypted_payload = None
            db.add(
                _medical_audit(
                    delivery.inbox_id,
                    "medical_dispatch",
                    "blocked",
                    reason_code=delivery.failure_reason,
                    resource_id=delivery.id,
                )
            )
            return True

        delivery.attempts += 1
        delivery.status = "PROCESSING"
        outbox.attempts += 1
        outbox.state = "dispatching"
        outbox.dispatch_until = datetime.now(UTC) + timedelta(seconds=config.worker_lease_seconds)
        expected_attempts = outbox.attempts
        delivery_id = delivery.id
        outbox_id = outbox.id
        inbox_id = delivery.inbox_id
        business_id = source_inbox.business_id
        db.add(
            _medical_audit(
                delivery.inbox_id,
                "medical_dispatch",
                "processing",
                resource_id=delivery.id,
                version=version,
            )
        )

    assert payload is not None and delivery_id is not None and outbox_id is not None
    assert inbox_id is not None

    provider_id: str | None = None
    failure_reason: str | None = None
    try:
        async with asyncio.timeout(config.worker_lease_seconds):
            provider_id = await transport.send_document(payload)
        if provider_id:
            delivery_state = "SENT"
            outbox_state = "accepted"
        else:
            delivery_state = "UNKNOWN"
            outbox_state = "unknown"
            failure_reason = "empty_provider_response"
    except NotSent:
        if expected_attempts < config.worker_max_attempts:
            delivery_state = "PENDING"
            outbox_state = "pending"
            failure_reason = "pre_send_retry"
        else:
            delivery_state = "FAILED"
            outbox_state = "failed"
            failure_reason = "provider_pre_send_failed"
    except TimeoutError:
        # Provider may have accepted the send before timeout; never auto-retry.
        delivery_state = "UNKNOWN"
        outbox_state = "unknown"
        failure_reason = "provider_timeout_ambiguous"
    except Exception:
        # Ambiguous provider failure after request left process; never auto-retry.
        delivery_state = "UNKNOWN"
        outbox_state = "unknown"
        failure_reason = "provider_outcome_ambiguous"

    async with sessions.begin() as db:
        if provider_id:
            await lock_key(db, "receipt:" + provider_id)
        current_outbox = await db.get_one(Outbox, outbox_id, with_for_update=True)
        current_delivery = await db.get_one(Delivery, delivery_id, with_for_update=True)
        if (
            current_outbox.state != "dispatching"
            or current_outbox.attempts != expected_attempts
            or current_delivery.status != "PROCESSING"
        ):
            return True

        current_outbox.state = outbox_state
        current_outbox.provider_message_id = provider_id
        current_outbox.dispatch_until = None
        current_delivery.status = delivery_state
        current_delivery.provider_message_id = provider_id
        current_delivery.failure_reason = failure_reason

        if delivery_state == "SENT":
            current_delivery.sent_at = datetime.now(UTC)
        elif delivery_state == "PENDING":
            current_outbox.next_attempt_at = backoff(current_outbox.attempts)

        if provider_id:
            await db.flush()
            await reconcile(db, business_id, provider_id)

        db.add(
            _medical_audit(
                inbox_id,
                "medical_dispatch",
                delivery_state.lower(),
                reason_code=failure_reason,
                resource_id=delivery_id,
            )
        )
    return True
