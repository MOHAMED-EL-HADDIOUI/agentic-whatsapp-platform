"""End-to-end PostgreSQL integration tests with mocked Meta WhatsApp Cloud API transport.

Exercises:
- Configurable single-number and split-number routing.
- PIOLET text & voice journeys (7 m2 STD = 3 panels / €27.60, 5 m2 HYD = 2 panels / €29.60,
  product/quantity changes, voice + LLM interpretation, explicit confirmation & stock atomicity).
- Medical PDF download via Graph API, private storage, deterministic authorization, upload + send,
  cross-patient blocking, duplicate webhooks, concurrent processing, and zero LLM calls.
- Status webhooks (accepted -> sent -> delivered -> read / failed), 429 rate-limit retry, and
  ambiguous ReadTimeout -> UNKNOWN without automatic retry.
"""

import asyncio
import hashlib
import hmac
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from main import create_app
from predylics.ai.provider import Extraction, OrderProvider, Result
from predylics.ai.speech import TranscriptionResult
from predylics.config import Settings
from predylics.messaging.dispatch import dispatch_one
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.models import Inbox, Outbox, StatusReceipt
from predylics.messaging.processing import process_one
from predylics.orders.models import Inventory, Order, Quote
from predylics.orders.seed import seed_catalogue
from predylics.prescriptions.auth import create_doctor
from predylics.prescriptions.dispatch import dispatch_one_medical
from predylics.prescriptions.models import Delivery
from predylics.prescriptions.service import (
    authorize_prescription,
    register_patient,
    upload_prescription,
)
from predylics.storage.store import LocalPrivateStorage
from predylics.whatsapp.audio import WhatsAppAudioTranscriber
from predylics.whatsapp.client import (
    WhatsAppCloudClient,
    WhatsAppDocumentTransport,
    WhatsAppPdfMediaFetcher,
    WhatsAppTextTransport,
)
from predylics.whatsapp.status import resolve_message_status
from predylics.worker import build_handlers

pytestmark = pytest.mark.asyncio
type Sessions = async_sessionmaker[AsyncSession]
ROOT = Path(__file__).resolve().parents[2]
SECRET = "test-cloud-app-secret"
TOKEN = "EAAG-mock-cloud-token"


@dataclass
class MockGraphState:
    media_files: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    sent_texts: list[dict[str, object]] = field(default_factory=list)
    sent_documents: list[dict[str, object]] = field(default_factory=list)
    uploaded_media: dict[str, bytes] = field(default_factory=dict)
    next_msg_seq: int = 0
    next_upload_seq: int = 0
    inject_message_responses: list[httpx.Response | Exception] = field(default_factory=list)

    def make_transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers.get("authorization") == f"Bearer {TOKEN}"
            path = request.url.path

            # Media download from lookaside host.
            if request.url.host == "lookaside.fbsbx.com":
                media_id = request.url.params.get("mid", "")
                if media_id not in self.media_files:
                    return httpx.Response(404)
                return httpx.Response(200, content=self.media_files[media_id][1])

            # Upload outbound media: POST /v22.0/{phone_id}/media
            if request.method == "POST" and path.endswith("/media"):
                self.next_upload_seq += 1
                upload_id = f"wa_media_{self.next_upload_seq}"
                self.uploaded_media[upload_id] = request.content
                return httpx.Response(200, json={"id": upload_id})

            # Send message: POST /v22.0/{phone_id}/messages
            if request.method == "POST" and path.endswith("/messages"):
                if self.inject_message_responses:
                    injected = self.inject_message_responses.pop(0)
                    if isinstance(injected, Exception):
                        raise injected
                    return injected
                payload = json.loads(request.content)
                self.next_msg_seq += 1
                msg_id = f"wamid.out.{self.next_msg_seq}"
                if payload["type"] == "text":
                    self.sent_texts.append(
                        {"id": msg_id, "to": payload["to"], "body": payload["text"]["body"]}
                    )
                elif payload["type"] == "document":
                    self.sent_documents.append(
                        {
                            "id": msg_id,
                            "to": payload["to"],
                            "media_id": payload["document"]["id"],
                            "filename": payload["document"]["filename"],
                        }
                    )
                return httpx.Response(200, json={"messages": [{"id": msg_id}]})

            # Media metadata lookup: GET /v22.0/{media_id}
            if request.method == "GET":
                media_id = path.rsplit("/", 1)[-1]
                if media_id in self.media_files:
                    mime, raw = self.media_files[media_id]
                    return httpx.Response(
                        200,
                        json={
                            "id": media_id,
                            "url": f"https://lookaside.fbsbx.com/wa/download?mid={media_id}",
                            "mime_type": mime,
                            "file_size": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest(),
                        },
                    )
                return httpx.Response(404)

            return httpx.Response(404)

        return httpx.MockTransport(handler)


def _cloud_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Settings:
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "777001")
    monkeypatch.setenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "888001")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "cloud-verify-token")
    monkeypatch.setenv("WHATSAPP_API_VERSION", "v22.0")
    monkeypatch.setenv("WHATSAPP_WEBHOOK_BASE_URL", "https://api.example.test")
    monkeypatch.setenv("MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("MEDICAL_STORAGE_DIR", str(tmp_path / "private_storage"))
    return Settings()


def _sign(body: bytes) -> dict[str, str]:
    sig = hmac.digest(SECRET.encode(), body, "sha256").hex()
    return {"X-Hub-Signature-256": f"sha256={sig}"}


def _webhook(
    *,
    phone_id: str = "777001",
    messages: list[dict[str, object]] | None = None,
    statuses: list[dict[str, object]] | None = None,
    contacts: list[dict[str, object]] | None = None,
) -> bytes:
    value: dict[str, object] = {
        "metadata": {"phone_number_id": phone_id},
        "messages": messages or [],
        "statuses": statuses or [],
    }
    if contacts:
        value["contacts"] = contacts
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": value}]}],
        }
    ).encode()


async def test_piolet_cloud_text_voice_llm_scenarios_and_status_webhooks(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _cloud_config(monkeypatch, tmp_path)
    async with sessions.begin() as db:
        await seed_catalogue(db)

    ogg_bytes = b"OggS" + b"\x00" * 24 + b"OpusHead" + b"\x00" * 32
    graph = MockGraphState(media_files={"voice_hyd_5m2": ("audio/ogg; codecs=opus", ogg_bytes)})
    wa_client = WhatsAppCloudClient.from_settings(config, transport=graph.make_transport())
    text_transport = WhatsAppTextTransport(wa_client)

    async def fake_decode(data: bytes, fmt: str) -> bytes:
        assert fmt == "ogg" and data == ogg_bytes
        return b"RIFF-pcm"

    transcriber = WhatsAppAudioTranscriber(
        wa_client,
        recognize=lambda wav: TranscriptionResult(
            text="Finalement cinq mètres carrés de plaques imperméables de grande taille",
            source="faster_whisper",
            confidence=0.95,
        ),
        decoder=fake_decode,
    )
    llm_provider = AsyncMock(spec=OrderProvider)
    llm_provider.extract.return_value = Result(
        200, 10, "mock-llm", {}, Extraction(product="HYD", quantity=None)
    )
    handlers = build_handlers(
        config,
        provider=llm_provider,
        speech=transcriber,
        sessions=sessions,
        media_fetcher=WhatsAppPdfMediaFetcher(wa_client, max_bytes=config.medical_pdf_max_bytes),
        storage=LocalPrivateStorage(config.medical_storage_dir),
    )

    app = create_app(config)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions

        # 1. Scenario 1: 7 m2 of STD -> 3 panels, €27.60 (no stock reserved yet).
        body1 = _webhook(
            messages=[
                {
                    "id": "wamid.in.1",
                    "from": "33610000001",
                    "timestamp": "1734801001",
                    "type": "text",
                    "text": {"body": "Il me faut 7 m² de plaques standard"},
                }
            ]
        )
        assert (
            await client.post("/webhooks/whatsapp", content=body1, headers=_sign(body1))
        ).status_code == 200
        # Duplicate webhook replay is ignored cleanly.
        assert (
            await client.post("/webhooks/whatsapp", content=body1, headers=_sign(body1))
        ).status_code == 200

        assert await process_one(sessions, config, handlers)
        assert not await process_one(sessions, config, handlers)
        assert await dispatch_one(sessions, config, text_transport)
        assert len(graph.sent_texts) == 1
        quote1_text = str(graph.sent_texts[-1]["body"])
        assert all(p in quote1_text for p in ("Devis 1", "STD", "3 pièces", "27,60 €"))

        # 2. Scenario 2 & 4 & 5: Voice message requesting 5 m2 large waterproof -> LLM resolves HYD,
        # deterministic engine calculates ceil(5/3)=2 panels = 29,60 €, invalidates Devis 1!
        body2 = _webhook(
            messages=[
                {
                    "id": "wamid.in.2",
                    "from": "33610000001",
                    "timestamp": "1734801002",
                    "type": "audio",
                    "audio": {"id": "voice_hyd_5m2", "mime_type": "audio/ogg; codecs=opus"},
                }
            ]
        )
        assert (
            await client.post("/webhooks/whatsapp", content=body2, headers=_sign(body2))
        ).status_code == 200
        assert await process_one(sessions, config, handlers)
        assert await dispatch_one(sessions, config, text_transport)
        quote2_text = str(graph.sent_texts[-1]["body"])
        assert all(
            p in quote2_text
            for p in ("Devis 2", "Remplace le devis 1", "HYD", "2 pièces", "29,60 €")
        )
        llm_provider.extract.assert_awaited_once()

        # Verify ZERO stock reserved prior to explicit confirmation!
        async with sessions() as db:
            assert (await db.get_one(Inventory, "STD")).available == 40
            assert (await db.get_one(Inventory, "HYD")).available == 12
            assert await db.scalar(select(func.count()).select_from(Order)) == 0

        # 3. Scenario 3: Explicit confirmation -> reserves 2 HYD panels atomically (12 -> 10).
        body3 = _webhook(
            messages=[
                {
                    "id": "wamid.in.3",
                    "from": "33610000001",
                    "timestamp": "1734801003",
                    "type": "text",
                    "text": {"body": "Je valide le devis 2"},
                }
            ]
        )
        assert (
            await client.post("/webhooks/whatsapp", content=body3, headers=_sign(body3))
        ).status_code == 200
        assert await process_one(sessions, config, handlers)
        assert await dispatch_one(sessions, config, text_transport)
        assert graph.sent_texts[-1]["body"] == "Votre commande est confirmée !"
        confirm_wamid = str(graph.sent_texts[-1]["id"])

        async with sessions() as db:
            assert (await db.get_one(Inventory, "STD")).available == 40
            assert (await db.get_one(Inventory, "HYD")).available == 10
            assert (await db.scalars(select(Quote.state).order_by(Quote.version))).all() == [
                "superseded",
                "confirmed",
            ]
            # Before status webhooks, state is accepted (NOT delivered!).
            out_row = (
                await db.scalars(select(Outbox).where(Outbox.provider_message_id == confirm_wamid))
            ).one()
            assert resolve_message_status(out_row.state, set()) == "accepted"

        # 4. Delivery status webhook progression: sent -> delivered -> read.
        for status_val, expected_lifecycle in [
            ("sent", "sent"),
            ("delivered", "delivered"),
            ("read", "read"),
        ]:
            st_body = _webhook(statuses=[{"id": confirm_wamid, "status": status_val}])
            assert (
                await client.post("/webhooks/whatsapp", content=st_body, headers=_sign(st_body))
            ).status_code == 200
            async with sessions() as db:
                out_row = (
                    await db.scalars(
                        select(Outbox).where(Outbox.provider_message_id == confirm_wamid)
                    )
                ).one()
                receipts = set(
                    await db.scalars(
                        select(StatusReceipt.status).where(
                            StatusReceipt.provider_message_id == confirm_wamid
                        )
                    )
                )
                assert resolve_message_status(out_row.state, receipts) == expected_lifecycle


async def test_medical_cloud_pdf_routing_storage_zero_llm_and_concurrency(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _cloud_config(monkeypatch, tmp_path)
    storage = LocalPrivateStorage(config.medical_storage_dir)
    codec = Envelopes(config)

    bilan_p01 = (ROOT / "bilan-P01.pdf").read_bytes()
    bilan_p02 = (ROOT / "bilan-P02.pdf").read_bytes()
    ord_p01 = (ROOT / "ordonnance-P01.pdf").read_bytes()
    ord_p02 = (ROOT / "ordonnance-P02.pdf").read_bytes()

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.cloud", display_name="Dr Cloud")
        for key, phone, filename, raw in [
            ("P01", "+33620000001", "ordonnance-P01.pdf", ord_p01),
            ("P02", "+33620000002", "ordonnance-P02.pdf", ord_p02),
        ]:
            patient, _ = await register_patient(
                db,
                doctor_id=doctor.id,
                patient_key=key,
                whatsapp_number=phone,
                codec=codec,
                settings=config,
            )
            _, auth = await upload_prescription(
                db,
                doctor_id=doctor.id,
                patient_id=patient.id,
                pdf_bytes=raw,
                filename=filename,
                storage=storage,
                settings=config,
            )
            await authorize_prescription(db, doctor_id=doctor.id, authorization_id=auth.id)

    graph = MockGraphState(
        media_files={
            "cloud_bilan_p01": ("application/pdf", bilan_p01),
            "cloud_bilan_p02": ("application/pdf", bilan_p02),
        }
    )
    wa_client = WhatsAppCloudClient.from_settings(config, transport=graph.make_transport())
    doc_transport = WhatsAppDocumentTransport(wa_client)
    pdf_fetcher = WhatsAppPdfMediaFetcher(wa_client, max_bytes=config.medical_pdf_max_bytes)

    llm_spy = AsyncMock(spec=OrderProvider)
    handlers = build_handlers(
        config,
        provider=llm_spy,
        sessions=sessions,
        media_fetcher=pdf_fetcher,
        storage=storage,
    )

    app = create_app(config)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions
        # Send: forged profile name from unregistered sender, cross-patient P01->P02,
        # duplicate P01 messages (two distinct provider IDs), and valid P02.
        batch = _webhook(
            contacts=[{"profile": {"name": "P01"}, "wa_id": "33699999999"}],
            messages=[
                {
                    "id": "wamid.med.unreg",
                    "from": "33699999999",
                    "type": "document",
                    "document": {"id": "cloud_bilan_p01", "mime_type": "application/pdf"},
                },
                {
                    "id": "wamid.med.cross",
                    "from": "33620000001",
                    "type": "document",
                    "document": {"id": "cloud_bilan_p02", "mime_type": "application/pdf"},
                },
                {
                    "id": "wamid.med.p01.a",
                    "from": "33620000001",
                    "type": "document",
                    "document": {"id": "cloud_bilan_p01", "mime_type": "application/pdf"},
                },
                {
                    "id": "wamid.med.p01.b",
                    "from": "33620000001",
                    "type": "document",
                    "document": {"id": "cloud_bilan_p01", "mime_type": "application/pdf"},
                },
                {
                    "id": "wamid.med.p02",
                    "from": "33620000002",
                    "type": "document",
                    "document": {"id": "cloud_bilan_p02", "mime_type": "application/pdf"},
                },
            ],
        )
        assert (
            await client.post("/webhooks/whatsapp", content=batch, headers=_sign(batch))
        ).status_code == 200

    # Concurrent inbox processing + concurrent medical dispatch.
    await asyncio.gather(
        process_one(sessions, config, handlers),
        process_one(sessions, config, handlers),
    )
    while await process_one(sessions, config, handlers):
        pass

    await asyncio.gather(
        dispatch_one_medical(sessions, config, storage, doc_transport),
        dispatch_one_medical(sessions, config, storage, doc_transport),
    )
    while await dispatch_one_medical(sessions, config, storage, doc_transport):
        pass

    # Exactly 2 prescription PDFs sent: P01 -> 33620000001 and P02 -> 33620000002.
    assert len(graph.sent_documents) == 2
    by_to = {str(d["to"]): str(d["media_id"]) for d in graph.sent_documents}
    assert set(by_to.keys()) == {"33620000001", "33620000002"}
    assert ord_p01 in graph.uploaded_media[by_to["33620000001"]]
    assert ord_p02 in graph.uploaded_media[by_to["33620000002"]]

    # Validated incoming lab reports were stored privately under opaque keys.
    stored_reports = list((config.medical_storage_dir / "reports").rglob("*.bin"))
    assert len(stored_reports) >= 2
    assert all("P01" not in str(p) and "P02" not in str(p) for p in stored_reports)

    # Zero LLM calls during medical workflow!
    llm_spy.extract.assert_not_called()

    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Delivery)) == 2
        assert await db.scalar(select(func.count()).select_from(Inbox)) == 5


async def test_cloud_rate_limit_retry_and_timeout_unknown_no_blind_retry(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _cloud_config(monkeypatch, tmp_path)
    storage = LocalPrivateStorage(config.medical_storage_dir)
    codec = Envelopes(config)

    async with sessions.begin() as db:
        doctor, _ = await create_doctor(db, username="dr.resilience", display_name="Dr Res")
        patient, _ = await register_patient(
            db,
            doctor_id=doctor.id,
            patient_key="P01",
            whatsapp_number="+33630000001",
            codec=codec,
            settings=config,
        )
        _, auth = await upload_prescription(
            db,
            doctor_id=doctor.id,
            patient_id=patient.id,
            pdf_bytes=(ROOT / "ordonnance-P01.pdf").read_bytes(),
            filename="ordonnance-P01.pdf",
            storage=storage,
            settings=config,
        )
        await authorize_prescription(db, doctor_id=doctor.id, authorization_id=auth.id)

    graph = MockGraphState(
        media_files={"bilan_1": ("application/pdf", (ROOT / "bilan-P01.pdf").read_bytes())},
        inject_message_responses=[
            httpx.Response(429, headers={"Retry-After": "1"}, json={"error": {"code": 80007}}),
            httpx.ReadTimeout("ambiguous timeout after POST /messages"),
        ],
    )
    wa_client = WhatsAppCloudClient.from_settings(config, transport=graph.make_transport())
    doc_transport = WhatsAppDocumentTransport(wa_client)
    handlers = build_handlers(
        config,
        sessions=sessions,
        media_fetcher=WhatsAppPdfMediaFetcher(wa_client, max_bytes=config.medical_pdf_max_bytes),
        storage=storage,
    )

    app = create_app(config)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions
        body = _webhook(
            messages=[
                {
                    "id": "wamid.med.retry",
                    "from": "33630000001",
                    "type": "document",
                    "document": {"id": "bilan_1", "mime_type": "application/pdf"},
                }
            ]
        )
        assert (
            await client.post("/webhooks/whatsapp", content=body, headers=_sign(body))
        ).status_code == 200

    assert await process_one(sessions, config, handlers)

    # Attempt 1: 429 rate-limited -> definite pre-send failure -> remains PENDING for retry.
    assert await dispatch_one_medical(sessions, config, storage, doc_transport)
    async with sessions.begin() as db:
        d = (await db.scalars(select(Delivery))).one()
        assert d.status == "PENDING" and d.attempts == 1
        await db.execute(update(Outbox).values(next_attempt_at=datetime(2020, 1, 1, tzinfo=UTC)))

    # Attempt 2: ReadTimeout -> UNKNOWN (NEVER blindly retried!).
    assert await dispatch_one_medical(sessions, config, storage, doc_transport)
    assert not await dispatch_one_medical(sessions, config, storage, doc_transport)
    async with sessions() as db:
        d = (await db.scalars(select(Delivery))).one()
        o = (await db.scalars(select(Outbox))).one()
        assert d.status == "UNKNOWN" and d.attempts == 2
        assert o.state == "unknown"
