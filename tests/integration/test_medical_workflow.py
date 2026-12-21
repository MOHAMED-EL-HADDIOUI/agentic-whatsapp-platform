import asyncio
import hashlib
import hmac
import io
import json
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from pypdf import PdfWriter
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from main import create_app
from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.messaging.dispatch import NotSent
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.ingress import persist_batch
from predylics.messaging.models import Outbox
from predylics.messaging.processing import process_one
from predylics.orders.handler import prepare_order
from predylics.prescriptions.auth import create_doctor
from predylics.prescriptions.dispatch import (
    DocumentDispatch,
    RecordingDocumentTransport,
    dispatch_one_medical,
)
from predylics.prescriptions.handler import LocalMediaFetcher, prepare_medical
from predylics.prescriptions.models import (
    Authorization,
    Delivery,
    Prescription,
    ReportReceipt,
)
from predylics.prescriptions.service import (
    MedicalServiceError,
    authorize_prescription,
    reconcile_delivery,
    register_patient,
    revoke_authorization,
    revoke_patient_registration,
    update_patient_whatsapp,
    upload_prescription,
)
from predylics.storage.store import LocalPrivateStorage
from predylics.whatsapp.events import Incoming

pytestmark = pytest.mark.asyncio
type Sessions = async_sessionmaker[AsyncSession]
ROOT = Path(__file__).resolve().parents[2]


def _make_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    if text:
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 10 100 Td ({safe}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _sign(body: bytes) -> dict[str, str]:
    sig = hmac.digest(b"test-signature-secret", body, "sha256").hex()
    return {"X-Hub-Signature-256": "sha256=" + sig}


def _webhook_doc(
    *, msg_id: str, sender_digits: str, media_id: str, business_id: str = "200"
) -> bytes:
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": business_id},
                                "messages": [
                                    {
                                        "id": msg_id,
                                        "from": sender_digits,
                                        "type": "document",
                                        "document": {
                                            "mime_type": "application/pdf",
                                            "id": media_id,
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }
    ).encode()


def _medical_handlers(
    sessions: Sessions, config: Settings, fetcher: LocalMediaFetcher
) -> dict[str, object]:
    return {
        "orders": prepare_order,
        "prescriptions": partial(
            prepare_medical, sessions=sessions, config=config, fetcher=fetcher
        ),
    }


async def _setup_patient_with_prescription(
    sessions: Sessions,
    config: Settings,
    storage: LocalPrivateStorage,
    *,
    doctor_id: UUID,
    patient_key: str,
    whatsapp_number: str,
    fixture_name: str,
    authorize: bool = True,
) -> tuple[UUID, UUID, UUID]:
    codec = Envelopes(config)
    async with sessions.begin() as db:
        patient, _ = await register_patient(
            db,
            doctor_id=doctor_id,
            patient_key=patient_key,
            whatsapp_number=whatsapp_number,
            codec=codec,
            settings=config,
        )
        prescription, auth = await upload_prescription(
            db,
            doctor_id=doctor_id,
            patient_id=patient.id,
            pdf_bytes=(ROOT / fixture_name).read_bytes(),
            filename=fixture_name,
            storage=storage,
            settings=config,
        )
        if authorize:
            await authorize_prescription(db, doctor_id=doctor_id, authorization_id=auth.id)
        return patient.id, prescription.id, auth.id


async def test_fixture_pairs_p01_and_p02_end_to_end_and_cross_patient_rejection(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    (media_dir / "rep_p02.pdf").write_bytes((ROOT / "bilan-P02.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.alice", display_name="Dr Alice")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33 6 00 00 00 01",
        fixture_name="ordonnance-P01.pdf",
    )
    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P02",
        whatsapp_number="0033-6-00-00-00-02",
        fixture_name="ordonnance-P02.pdf",
    )

    app = create_app(messaging)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions
        # Cross-patient attempts: P01->P02, P02->P01, and unregistered->P01.
        for msg_id, sender, media_id in [
            ("cross-1", "33600000001", "rep_p02"),
            ("cross-2", "33600000002", "rep_p01"),
            ("unreg-1", "33699999999", "rep_p01"),
        ]:
            body = _webhook_doc(msg_id=msg_id, sender_digits=sender, media_id=media_id)
            assert (
                await client.post("/webhooks/whatsapp", content=body, headers=_sign(body))
            ).status_code == 200

        # Valid matching reports for P01 and P02 (including duplicate message replay for P01).
        for msg_id, sender, media_id in [
            ("valid-p01", "33600000001", "rep_p01"),
            ("valid-p01", "33600000001", "rep_p01"),
            ("valid-p02", "33600000002", "rep_p02"),
        ]:
            body = _webhook_doc(msg_id=msg_id, sender_digits=sender, media_id=media_id)
            assert (
                await client.post("/webhooks/whatsapp", content=body, headers=_sign(body))
            ).status_code == 200

    handlers = _medical_handlers(sessions, messaging, fetcher)
    while await process_one(sessions, messaging, handlers):  # type: ignore[arg-type]
        pass

    transport = RecordingDocumentTransport()
    while await dispatch_one_medical(sessions, messaging, storage, transport):
        pass

    assert len(transport.sent) == 2
    by_recipient = {item.recipient_whatsapp_id: item.document_sha256 for item in transport.sent}
    assert by_recipient == {
        "33600000001": hashlib.sha256((ROOT / "ordonnance-P01.pdf").read_bytes()).hexdigest(),
        "33600000002": hashlib.sha256((ROOT / "ordonnance-P02.pdf").read_bytes()).hexdigest(),
    }

    async with sessions() as db:
        deliveries = (await db.scalars(select(Delivery))).all()
        assert len(deliveries) == 2
        assert all(d.status == "SENT" and d.sent_at is not None for d in deliveries)


async def test_unregistered_sender_never_fetches_media(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    fetcher = AsyncMock()
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-unreg",
                    sender="33688888888",
                    kind="document",
                    content="rep_p01",
                )
            ],
            Envelopes(messaging),
        )
    handlers = {
        "orders": prepare_order,
        "prescriptions": partial(
            prepare_medical, sessions=sessions, config=messaging, fetcher=fetcher
        ),
    }
    assert await process_one(sessions, messaging, handlers)
    fetcher.fetch_pdf.assert_not_awaited()
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 0
        reason = await db.scalar(
            select(AuditEvent.reason_code).where(AuditEvent.action == "identity_match")
        )
        assert reason == "unregistered_sender"


async def test_duplicate_phone_registration_and_missing_or_ambiguous_report_ids(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "no_id.pdf").write_bytes(_make_pdf("Lab report without patient identifier"))
    (media_dir / "ambig.pdf").write_bytes(
        _make_pdf("Identifiant patient fictif / P01 and Identifiant patient fictif / P02")
    )
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.bob", display_name="Dr Bob")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33611111111",
        fixture_name="ordonnance-P01.pdf",
    )

    # Duplicate active WhatsApp number must be rejected.
    with pytest.raises(MedicalServiceError) as exc_info:
        async with sessions.begin() as db:
            await register_patient(
                db,
                doctor_id=doctor_id,
                patient_key="P02",
                whatsapp_number="0033 6 11 11 11 11",
                codec=codec,
                settings=messaging,
            )
    assert exc_info.value.reason_code == "duplicate_whatsapp_number"

    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-noid",
                    sender="33611111111",
                    kind="document",
                    content="no_id",
                ),
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-ambig",
                    sender="33611111111",
                    kind="document",
                    content="ambig",
                ),
            ],
            codec,
        )

    handlers = _medical_handlers(sessions, messaging, fetcher)
    while await process_one(sessions, messaging, handlers):  # type: ignore[arg-type]
        pass

    transport = RecordingDocumentTransport()
    assert not await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not transport.sent
    async with sessions() as db:
        reasons = set(
            await db.scalars(
                select(AuditEvent.reason_code).where(AuditEvent.action == "report_validate")
            )
        )
        assert {"missing_patient_identifier", "ambiguous_patient_identifier"} <= reasons


async def test_authorization_states_pending_revoked_superseded_and_revoked_after_queue(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.carol", display_name="Dr Carol")
        doctor_id = doctor.id

    # 1. Pending (unapproved) prescription must not trigger delivery.
    patient_id, _, auth1_id = await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33622222222",
        fixture_name="ordonnance-P01.pdf",
        authorize=False,
    )
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-pending",
                    sender="33622222222",
                    kind="document",
                    content="rep_p01",
                )
            ],
            codec,
        )
    handlers = _medical_handlers(sessions, messaging, fetcher)
    assert await process_one(sessions, messaging, handlers)  # type: ignore[arg-type]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 0
        assert (
            await db.scalar(
                select(AuditEvent.reason_code).where(AuditEvent.action == "dispatch_eligibility")
            )
            == "authorization_pending"
        )

    # 2. Authorize v1, then replace with v2 (v1 becomes superseded, v2 starts pending).
    async with sessions.begin() as db:
        await authorize_prescription(db, doctor_id=doctor_id, authorization_id=auth1_id)
        v2_pdf = _make_pdf("Ordonnance fictive • P01\nIdentifiant patient fictif / P01\nVersion 2")
        p2, auth2 = await upload_prescription(
            db,
            doctor_id=doctor_id,
            patient_id=patient_id,
            pdf_bytes=v2_pdf,
            filename="ordonnance-v2.pdf",
            storage=storage,
            settings=messaging,
            replace_existing=True,
            replace_reason="updated_dosage",
        )
        assert p2.version == 2
        auth2_id = auth2.id

    async with sessions() as db:
        old_auth = await db.get_one(Authorization, auth1_id)
        assert old_auth.status == "superseded" and old_auth.superseded_by_prescription_id == p2.id

    # Still pending v2 -> no delivery.
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-superseded",
                    sender="33622222222",
                    kind="document",
                    content="rep_p01",
                )
            ],
            codec,
        )
    assert await process_one(sessions, messaging, handlers)  # type: ignore[arg-type]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 0

    # 3. Explicitly authorize v2, queue delivery, THEN revoke authorization BEFORE dispatch!
    async with sessions.begin() as db:
        await authorize_prescription(db, doctor_id=doctor_id, authorization_id=auth2_id)
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-queued-then-revoked",
                    sender="33622222222",
                    kind="document",
                    content="rep_p01",
                )
            ],
            codec,
        )
    assert await process_one(sessions, messaging, handlers)  # type: ignore[arg-type]
    async with sessions() as db:
        queued = (await db.scalars(select(Delivery))).one()
        assert queued.status == "PENDING"

    # Doctor revokes authorization while delivery is still PENDING in outbox.
    async with sessions.begin() as db:
        await revoke_authorization(
            db, doctor_id=doctor_id, authorization_id=auth2_id, reason="clinical_hold"
        )

    transport = RecordingDocumentTransport()
    assert await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not transport.sent
    async with sessions() as db:
        final = (await db.scalars(select(Delivery))).one()
        assert final.status == "FAILED"
        assert final.failure_reason == "authorization_revoked"


async def test_concurrent_duplicate_report_processing_delivers_once(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.dave", display_name="Dr Dave")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33633333333",
        fixture_name="ordonnance-P01.pdf",
    )

    # Two distinct WhatsApp message IDs carrying the same report PDF.
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="dup-1",
                    sender="33633333333",
                    kind="document",
                    content="rep_p01",
                ),
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="dup-2",
                    sender="33633333333",
                    kind="document",
                    content="rep_p01",
                ),
            ],
            codec,
        )

    handlers = _medical_handlers(sessions, messaging, fetcher)
    # Run concurrent workers against inbox and then concurrent dispatchers.
    await asyncio.gather(
        process_one(sessions, messaging, handlers),  # type: ignore[arg-type]
        process_one(sessions, messaging, handlers),  # type: ignore[arg-type]
    )
    while await process_one(sessions, messaging, handlers):  # type: ignore[arg-type]
        pass

    transport = RecordingDocumentTransport()
    await asyncio.gather(
        dispatch_one_medical(sessions, messaging, storage, transport),
        dispatch_one_medical(sessions, messaging, storage, transport),
    )
    while await dispatch_one_medical(sessions, messaging, storage, transport):
        pass

    assert len(transport.sent) == 1
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ReportReceipt)) == 1
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 1
        suppressed = await db.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action == "duplicate_suppression")
        )
        assert suppressed == 1


async def test_provider_failure_retry_and_ambiguous_timeout_unknown_with_reconciliation(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    (media_dir / "rep_p02.pdf").write_bytes((ROOT / "bilan-P02.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.eve", display_name="Dr Eve")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33644444441",
        fixture_name="ordonnance-P01.pdf",
    )
    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P02",
        whatsapp_number="+33644444442",
        fixture_name="ordonnance-P02.pdf",
    )

    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-timeout",
                    sender="33644444441",
                    kind="document",
                    content="rep_p01",
                ),
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-fail",
                    sender="33644444442",
                    kind="document",
                    content="rep_p02",
                ),
            ],
            codec,
        )

    handlers = _medical_handlers(sessions, messaging, fetcher)
    while await process_one(sessions, messaging, handlers):  # type: ignore[arg-type]
        pass

    # First delivery (P01): NotSent retries once, then TimeoutError -> UNKNOWN (no auto retry).
    # Second delivery (P02): NotSent twice with worker_max_attempts=2 -> FAILED.
    config = messaging.model_copy(update={"worker_max_attempts": 2})

    class ScriptedTransport:
        def __init__(self) -> None:
            self.calls: list[str] = []

        async def send_document(self, dispatch: DocumentDispatch) -> str:
            self.calls.append(dispatch.recipient_whatsapp_id)
            if dispatch.recipient_whatsapp_id == "33644444441":
                if self.calls.count("33644444441") == 1:
                    raise NotSent("connection refused before send")
                raise TimeoutError("timed out awaiting provider ack")
            raise NotSent("pre-send failure")

    transport = ScriptedTransport()
    # Attempt 1 on P01 -> NotSent -> stays PENDING with backoff.
    assert await dispatch_one_medical(sessions, config, storage, transport)
    # Reset next_attempt_at so P01 is immediately eligible for attempt 2.
    async with sessions.begin() as db:
        await db.execute(update(Outbox).values(next_attempt_at=datetime(2020, 1, 1, tzinfo=UTC)))
    # Attempt 2 on P01 -> TimeoutError -> UNKNOWN!
    assert await dispatch_one_medical(sessions, config, storage, transport)
    # Attempt 1 & 2 on P02 -> NotSent -> FAILED.
    assert await dispatch_one_medical(sessions, config, storage, transport)
    async with sessions.begin() as db:
        await db.execute(update(Outbox).values(next_attempt_at=datetime(2020, 1, 1, tzinfo=UTC)))
    assert await dispatch_one_medical(sessions, config, storage, transport)
    # No further dispatch should ever retry P01 (UNKNOWN) or P02 (FAILED).
    assert not await dispatch_one_medical(sessions, config, storage, transport)
    assert transport.calls.count("33644444441") == 2
    assert transport.calls.count("33644444442") == 2

    async with sessions() as db:
        p01_delivery = (
            await db.scalars(select(Delivery).where(Delivery.status == "UNKNOWN"))
        ).one()
        p02_delivery = (await db.scalars(select(Delivery).where(Delivery.status == "FAILED"))).one()
        assert p01_delivery.failure_reason == "provider_timeout_ambiguous"
        assert p02_delivery.failure_reason == "provider_pre_send_failed"
        unknown_id = p01_delivery.id

    # Doctor manually reconciles UNKNOWN delivery as confirmed_sent.
    async with sessions.begin() as db:
        reconciled = await reconcile_delivery(
            db,
            doctor_id=doctor_id,
            delivery_id=unknown_id,
            outcome="confirmed_sent",
            note="Verified in provider dashboard",
            provider_message_id="wamid.reconciled.1",
        )
        assert reconciled.status == "SENT"
        assert reconciled.reconciled_by == doctor_id
        assert reconciled.provider_message_id == "wamid.reconciled.1"


async def test_registration_change_or_revocation_and_storage_tamper_block_dispatch(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.frank", display_name="Dr Frank")
        doctor_id = doctor.id

    patient_id, _, _ = await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33655555551",
        fixture_name="ordonnance-P01.pdf",
    )
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-reg-revoked",
                    sender="33655555551",
                    kind="document",
                    content="rep_p01",
                )
            ],
            codec,
        )
    handlers = _medical_handlers(sessions, messaging, fetcher)
    assert await process_one(sessions, messaging, handlers)  # type: ignore[arg-type]

    # Doctor changes patient's WhatsApp number after delivery was queued -> old number revoked!
    async with sessions.begin() as db:
        await update_patient_whatsapp(
            db,
            doctor_id=doctor_id,
            patient_id=patient_id,
            new_whatsapp_number="+33655555552",
            reason="patient_new_phone",
            codec=codec,
            settings=messaging,
        )

    transport = RecordingDocumentTransport()
    assert await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not transport.sent
    async with sessions() as db:
        delivery = (await db.scalars(select(Delivery))).one()
        assert delivery.status == "FAILED"
        assert delivery.failure_reason == "registration_revoked_or_missing"

    # Also test revoking the new registration explicitly.
    async with sessions.begin() as db:
        revoked = await revoke_patient_registration(
            db, doctor_id=doctor_id, patient_id=patient_id, reason="left_practice"
        )
        assert revoked.revoked_at is not None


async def test_doctor_management_api_lifecycle_duplicate_pdf_and_privacy(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    config = messaging.model_copy(
        update={
            "medical_storage_dir": tmp_path / "api_storage",
            "doctor_bootstrap_token": SecretStr("bootstrap-secret-token"),
        }
    )
    app = create_app(config)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions

        # Bootstrap doctor via header token.
        resp = await client.post(
            "/api/medical/doctors",
            json={"username": "dr.house", "display_name": "Dr House"},
            headers={"X-Bootstrap-Token": "bootstrap-secret-token"},
        )
        assert resp.status_code == 201
        doctor_token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {doctor_token}"}

        # Register patient P01 via API.
        p1 = await client.post(
            "/api/medical/patients",
            json={"patient_key": "p01", "whatsapp_number": "+33 6 77 77 77 01"},
            headers=headers,
        )
        assert p1.status_code == 201
        p1_id = p1.json()["patient_id"]
        assert p1.json()["whatsapp_e164"] == "+33677777701"

        # Upload mismatched P02 prescription for P01 -> rejected 400.
        wrong = await client.post(
            f"/api/medical/patients/{p1_id}/prescriptions",
            files={
                "file": (
                    "ordonnance-P02.pdf",
                    (ROOT / "ordonnance-P02.pdf").read_bytes(),
                    "application/pdf",
                )
            },
            headers=headers,
        )
        assert wrong.status_code == 400
        assert wrong.json()["detail"] == "patient_identifier_mismatch"

        # Upload unsafe traversal filename -> rejected 400.
        traversal = await client.post(
            f"/api/medical/patients/{p1_id}/prescriptions",
            files={
                "file": (
                    "../evil.pdf",
                    (ROOT / "ordonnance-P01.pdf").read_bytes(),
                    "application/pdf",
                )
            },
            headers=headers,
        )
        assert traversal.status_code == 400
        assert traversal.json()["detail"] == "unsafe_filename"

        # Upload valid P01 prescription -> starts pending (not authorized).
        ok = await client.post(
            f"/api/medical/patients/{p1_id}/prescriptions",
            files={
                "file": (
                    "ordonnance-P01.pdf",
                    (ROOT / "ordonnance-P01.pdf").read_bytes(),
                    "application/pdf",
                )
            },
            headers=headers,
        )
        assert ok.status_code == 201
        auth_id = ok.json()["authorization_id"]
        assert ok.json()["authorization_status"] == "pending"

        # Duplicate prescription fingerprint -> rejected 409.
        dup = await client.post(
            f"/api/medical/patients/{p1_id}/prescriptions",
            files={
                "file": (
                    "ordonnance-P01-copy.pdf",
                    (ROOT / "ordonnance-P01.pdf").read_bytes(),
                    "application/pdf",
                )
            },
            headers=headers,
        )
        assert dup.status_code == 409
        assert dup.json()["detail"] == "duplicate_document_fingerprint"

        # Explicitly authorize prescription.
        approved = await client.post(
            f"/api/medical/authorizations/{auth_id}/authorize",
            headers=headers,
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "authorized"
        assert approved.json()["authorized_at"] is not None

        # Inspect patient history and audit trail.
        hist = await client.get(f"/api/medical/patients/{p1_id}/history", headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()["prescriptions"]) == 1
        assert hist.json()["prescriptions"][0]["authorization_status"] == "authorized"

        audit_resp = await client.get("/api/medical/audit", headers=headers)
        assert audit_resp.status_code == 200
        audit_text = audit_resp.text
        assert doctor_token not in audit_text
        assert "marqueur fictif" not in audit_text
        assert "Pièce jointe" not in audit_text

        # Rotate medical WhatsApp business number via API without editing env/code.
        rotated = await client.put(
            "/api/medical/config/business-number",
            json={"business_id": "299", "reason": "new_clinic_number"},
            headers=headers,
        )
        assert rotated.status_code == 200
        assert rotated.json() == {"business_id": "299", "version": 1}

        # Old registration on business_id=200 was automatically revoked.
        patients = await client.get("/api/medical/patients", headers=headers)
        assert patients.status_code == 200
        assert patients.json()[0]["active"] is False

        # Revoke authorization with explicit reason.
        rev = await client.post(
            f"/api/medical/authorizations/{auth_id}/revoke",
            json={"reason": "superseded_externally"},
            headers=headers,
        )
        assert rev.status_code == 200
        assert rev.json()["status"] == "revoked"
        assert rev.json()["revocation_reason"] == "superseded_externally"


async def test_database_enforces_unique_delivery_idempotency_key(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.grace", display_name="Dr Grace")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33666666661",
        fixture_name="ordonnance-P01.pdf",
    )
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-idem",
                    sender="33666666661",
                    kind="document",
                    content="rep_p01",
                )
            ],
            codec,
        )
    handlers = _medical_handlers(sessions, messaging, fetcher)
    assert await process_one(sessions, messaging, handlers)  # type: ignore[arg-type]

    async with sessions() as db:
        existing = (await db.scalars(select(Delivery))).one()
        assert existing.idempotency_key is not None
        dup_key = existing.idempotency_key
        patient_id = existing.patient_id
        auth_id = existing.authorization_id
        report_id = existing.report_id
        inbox_id = existing.inbox_id
        outbox_id = existing.outbox_id

    with pytest.raises(IntegrityError):
        async with sessions.begin() as db:
            db.add(
                Delivery(
                    authorization_id=auth_id,
                    patient_id=patient_id,
                    report_id=report_id,
                    inbox_id=inbox_id,
                    outbox_id=outbox_id,
                    idempotency_key=dup_key,
                    status="PENDING",
                )
            )


async def test_storage_tampering_and_expired_lease_and_not_sent_reconciliation(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    (media_dir / "rep_p02.pdf").write_bytes((ROOT / "bilan-P02.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)
    codec = Envelopes(messaging)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.helen", display_name="Dr Helen")
        doctor_id = doctor.id

    _, p1_rx_id, _ = await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33688888801",
        fixture_name="ordonnance-P01.pdf",
    )
    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P02",
        whatsapp_number="+33688888802",
        fixture_name="ordonnance-P02.pdf",
    )

    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-tamper",
                    sender="33688888801",
                    kind="document",
                    content="rep_p01",
                ),
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-lease",
                    sender="33688888802",
                    kind="document",
                    content="rep_p02",
                ),
            ],
            codec,
        )

    handlers = _medical_handlers(sessions, messaging, fetcher)
    while await process_one(sessions, messaging, handlers):  # type: ignore[arg-type]
        pass

    # Tamper with stored P01 prescription bytes on disk before dispatch.
    async with sessions() as db:
        rx = await db.get_one(Prescription, p1_rx_id)
        tamper_path = (
            tmp_path / "storage" / "prescriptions" / rx.object_key / f"{rx.object_version}.bin"
        )
        tamper_path.write_bytes(b"corrupted-bytes")

    transport = RecordingDocumentTransport()
    assert await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not transport.sent
    async with sessions() as db:
        p1_del = (
            await db.scalars(select(Delivery).where(Delivery.prescription_id == p1_rx_id))
        ).one()
        assert p1_del.status == "FAILED"
        assert p1_del.failure_reason == "digest_mismatch"

    # Simulate worker crash mid-dispatch on P02 (expired dispatching lease -> UNKNOWN, no retry).
    async with sessions.begin() as db:
        p2_del = (
            await db.scalars(select(Delivery).where(Delivery.prescription_id != p1_rx_id))
        ).one()
        p2_del.status = "PROCESSING"
        p2_outbox = await db.get_one(Outbox, p2_del.outbox_id)
        p2_outbox.state = "dispatching"
        p2_outbox.dispatch_until = datetime(2020, 1, 1, tzinfo=UTC)
        p2_del_id = p2_del.id

    assert await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not await dispatch_one_medical(sessions, messaging, storage, transport)
    assert not transport.sent
    async with sessions() as db:
        expired = await db.get_one(Delivery, p2_del_id)
        assert expired.status == "UNKNOWN"
        assert expired.failure_reason == "dispatch_lease_expired"

    # Doctor reconciles UNKNOWN as confirmed_not_sent.
    async with sessions.begin() as db:
        reconciled = await reconcile_delivery(
            db,
            doctor_id=doctor_id,
            delivery_id=p2_del_id,
            outcome="confirmed_not_sent",
            note="Checked WhatsApp logs, never delivered",
        )
        assert reconciled.status == "FAILED"
        assert reconciled.reconciliation_outcome == "confirmed_not_sent"


async def test_medical_pipeline_never_invokes_order_ai_providers(
    sessions: Sessions, messaging: Settings, tmp_path: Path
) -> None:
    from predylics.worker import build_handlers

    storage = LocalPrivateStorage(tmp_path / "storage")
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "rep_p01.pdf").write_bytes((ROOT / "bilan-P01.pdf").read_bytes())
    fetcher = LocalMediaFetcher(media_dir, max_bytes=messaging.medical_pdf_max_bytes)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.iris", display_name="Dr Iris")
        doctor_id = doctor.id

    await _setup_patient_with_prescription(
        sessions,
        messaging,
        storage,
        doctor_id=doctor_id,
        patient_key="P01",
        whatsapp_number="+33699999901",
        fixture_name="ordonnance-P01.pdf",
    )

    ai_provider = AsyncMock()
    speech_provider = AsyncMock()
    handlers = build_handlers(
        messaging,
        provider=ai_provider,
        speech=speech_provider,
        sessions=sessions,
        media_fetcher=fetcher,
    )
    async with sessions.begin() as db:
        await persist_batch(
            db,
            [
                Incoming(
                    business_id="200",
                    workflow="prescriptions",
                    provider_id="m-no-ai",
                    sender="33699999901",
                    kind="document",
                    content="rep_p01",
                )
            ],
            Envelopes(messaging),
        )
    assert await process_one(sessions, messaging, handlers)
    transport = RecordingDocumentTransport()
    assert await dispatch_one_medical(sessions, messaging, storage, transport)
    assert len(transport.sent) == 1
    ai_provider.extract.assert_not_called()
    speech_provider.assert_not_called()
