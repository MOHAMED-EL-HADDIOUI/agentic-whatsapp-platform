import asyncio
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from predylics.audit.models import AuditEvent
from predylics.messaging.models import Inbox, Outbox
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Patient,
    Prescription,
    Registration,
    Report,
    ReportReceipt,
)
from predylics.prescriptions.persistence import claim_delivery

pytestmark = pytest.mark.asyncio
type Sessions = async_sessionmaker[AsyncSession]
ROOT = Path(__file__).resolve().parents[2]


def digest(document: str) -> bytes:
    return sha256((ROOT / document).read_bytes()).digest()


def incoming(patient: str) -> Inbox:
    return Inbox(
        business_id="doctor",
        sender_key=patient,
        workflow="prescriptions",
        provider_message_id=str(uuid4()),
    )


async def enroll(
    db: AsyncSession, key: str, *, expired: bool = False
) -> tuple[Inbox, Authorization]:
    patient = Patient(patient_key=key)
    message = incoming(key)
    db.add_all([patient, message])
    await db.flush()
    report = Report(patient_id=patient.id, digest=digest(f"bilan-{key}.pdf"))
    prescription = Prescription(
        patient_id=patient.id,
        object_key=str(uuid4()),
        object_version="1",
        digest=digest(f"ordonnance-{key}.pdf"),
    )
    registration = Registration(
        patient_id=patient.id, business_id="doctor", sender_key=key, verified_by=uuid4()
    )
    db.add_all([report, prescription, registration])
    await db.flush()
    grant = Authorization(
        patient_id=patient.id,
        report_id=report.id,
        prescription_id=prescription.id,
        approved_by=uuid4(),
    )
    if expired:
        grant.created_at = datetime.now(UTC) - timedelta(days=2)
        grant.expires_at = datetime.now(UTC) - timedelta(days=1)
    db.add(grant)
    await db.flush()
    return message, grant


async def test_fixture_pairs_and_wrong_senders(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        first, _ = await enroll(db, "P01")
        second, _ = await enroll(db, "P02")
        unknown = incoming("unknown")
        db.add(unknown)
        await db.flush()
        for event, key in [(first, "P02"), (second, "P01"), (unknown, "P01")]:
            assert (
                await claim_delivery(
                    db, inbox_id=event.id, report_digest=digest(f"bilan-{key}.pdf")
                )
                is None
            )
        assert await db.scalar(select(Outbox.id)) is None
        for event, key in [(first, "P01"), (second, "P02")]:
            result = await claim_delivery(
                db, inbox_id=event.id, report_digest=digest(f"bilan-{key}.pdf")
            )
            assert result
            document = await db.scalar(
                select(Prescription.digest)
                .join(Authorization, Authorization.prescription_id == Prescription.id)
                .join(Delivery, Delivery.authorization_id == Authorization.id)
                .where(Delivery.id == result, Delivery.inbox_id == event.id)
            )
            assert document == digest(f"ordonnance-{key}.pdf")


async def test_duplicate_upload_race_creates_one_intent(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        first, _ = await enroll(db, "P01")
        retry = incoming("P01")
        db.add(retry)
    report_digest = digest("bilan-P01.pdf")

    async def claim(message: UUID) -> UUID | None:
        async with sessions.begin() as db:
            return await claim_delivery(db, inbox_id=message, report_digest=report_digest)

    results = await asyncio.gather(claim(first.id), claim(retry.id))
    assert results.count(None) == 1
    assert await claim(first.id) is None
    async with sessions() as db:
        for table in (ReportReceipt, Delivery, Outbox, AuditEvent):
            assert await db.scalar(select(func.count()).select_from(table)) == 1


@pytest.mark.parametrize("blocked", ["identity", "grant", "expired", "missing"])
async def test_inactive_or_missing_permission(sessions: Sessions, blocked: str) -> None:
    async with sessions.begin() as db:
        event, grant = await enroll(db, "P01", expired=blocked == "expired")
        now = datetime.now(UTC)
        if blocked == "identity":
            await db.execute(update(Registration).values(revoked_at=now))
        elif blocked == "grant":
            grant.revoked_at = now
        elif blocked == "missing":
            await db.delete(grant)
        await db.flush()
        assert (
            await claim_delivery(db, inbox_id=event.id, report_digest=digest("bilan-P01.pdf"))
            is None
        )
        assert await db.scalar(select(Outbox.id)) is None


async def test_database_rejects_cross_patient_and_ambiguous_grants(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        _, first = await enroll(db, "P01")
        _, second = await enroll(db, "P02")
    with pytest.raises(IntegrityError, match="fk_authorizations_prescription_id"):
        async with sessions.begin() as db:
            db.add(
                Authorization(
                    patient_id=first.patient_id,
                    report_id=first.report_id,
                    prescription_id=second.prescription_id,
                    approved_by=uuid4(),
                    revoked_at=datetime.now(UTC),
                )
            )
    with pytest.raises(IntegrityError, match="uq_active_report_grant"):
        async with sessions.begin() as db:
            db.add(
                Authorization(
                    patient_id=first.patient_id,
                    report_id=first.report_id,
                    prescription_id=first.prescription_id,
                    approved_by=uuid4(),
                )
            )
    with pytest.raises(IntegrityError, match="uq_active_sender"):
        async with sessions.begin() as db:
            db.add(
                Registration(
                    patient_id=second.patient_id,
                    business_id="doctor",
                    sender_key="P01",
                    verified_by=uuid4(),
                )
            )


async def test_cannot_redirect_authorized_delivery(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        event, _ = await enroll(db, "P01")
        other, _ = await enroll(db, "P02")
        other_reply = Outbox(inbox_id=other.id, action_key="unrelated")
        db.add(other_reply)
        assert await claim_delivery(db, inbox_id=event.id, report_digest=digest("bilan-P01.pdf"))
    with pytest.raises(IntegrityError, match="fk_deliveries_outbox_id"):
        async with sessions.begin() as db:
            await db.execute(update(Delivery).values(outbox_id=other_reply.id))


async def test_versioned_documents_and_permissions_cannot_be_rewritten(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        await enroll(db, "P01")
        await db.execute(update(Authorization).values(revoked_at=datetime.now(UTC)))
    for statement in (
        update(Prescription).values(object_version="2"),
        update(Authorization).values(revoked_at=None),
        update(Registration).values(sender_key="replacement"),
    ):
        with pytest.raises(IntegrityError, match="immutable snapshot"):
            async with sessions.begin() as db:
                await db.execute(statement)
