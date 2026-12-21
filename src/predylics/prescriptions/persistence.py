"""Claim a verified report once. Dispatching still requires a fresh revalidation check."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.messaging.models import Inbox, Outbox
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Registration,
    Report,
    ReportReceipt,
)


async def claim_delivery(
    session: AsyncSession, *, inbox_id: UUID, report_digest: bytes
) -> UUID | None:
    """Inside session.begin(), bind a verified report to a single authorized send intent."""
    message = await session.get(Inbox, inbox_id)
    if message is None or message.workflow != "prescriptions":
        return None
    registration = await session.scalar(
        select(Registration)
        .where(
            Registration.business_id == message.business_id,
            Registration.sender_key == message.sender_key,
            Registration.revoked_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if registration is None:
        return None
    patient_id = registration.patient_id
    report_id = await session.scalar(
        select(Report.id)
        .where(Report.patient_id == patient_id, Report.digest == report_digest)
        .with_for_update()
    )
    if report_id is None:
        return None
    if await session.scalar(
        select(ReportReceipt.id).where(
            or_(ReportReceipt.report_id == report_id, ReportReceipt.inbox_id == inbox_id)
        )
    ):
        return None

    # Prefer an explicit report-bound grant, otherwise fall back to the single active patient grant.
    active_filter = (
        Authorization.patient_id == patient_id,
        Authorization.status == "authorized",
        Authorization.revoked_at.is_(None),
        or_(
            Authorization.expires_at.is_(None),
            Authorization.expires_at > func.clock_timestamp(),
        ),
    )
    authorization = await session.scalar(
        select(Authorization)
        .where(*active_filter, Authorization.report_id == report_id)
        .with_for_update()
    )
    if authorization is None:
        authorization = await session.scalar(
            select(Authorization)
            .where(*active_filter, Authorization.report_id.is_(None))
            .with_for_update()
        )
    if authorization is None:
        return None

    receipt = ReportReceipt(
        report_id=report_id,
        patient_id=patient_id,
        registration_id=registration.id,
        inbox_id=inbox_id,
        business_id=message.business_id,
        sender_key=message.sender_key,
    )
    intent = Outbox(inbox_id=inbox_id, action_key=f"release:{report_id}")
    session.add_all([receipt, intent])
    await session.flush()
    delivery = Delivery(
        authorization_id=authorization.id,
        patient_id=patient_id,
        prescription_id=authorization.prescription_id,
        registration_id=registration.id,
        report_id=report_id,
        inbox_id=inbox_id,
        outbox_id=intent.id,
        idempotency_key=f"delivery:{patient_id}:{report_id}:{authorization.id}",
        status="PENDING",
    )
    session.add(delivery)
    await session.flush()
    session.add(
        AuditEvent(
            correlation_id=inbox_id,
            actor_role="system",
            action="release",
            outcome="queued",
            resource_id=delivery.id,
        )
    )
    return delivery.id
