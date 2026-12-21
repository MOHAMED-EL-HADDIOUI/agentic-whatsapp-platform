import hashlib
import json

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from predylics.ai.speech import TranscriptionResult
from predylics.config import Settings
from predylics.messaging.dispatch import NotSent
from predylics.messaging.envelopes import Reply
from predylics.prescriptions.dispatch import DocumentDispatch
from predylics.prescriptions.handler import MediaFetchError
from predylics.whatsapp.audio import WhatsAppAudioTranscriber, validate_audio_bytes
from predylics.whatsapp.client import (
    WhatsAppAmbiguousError,
    WhatsAppCloudClient,
    WhatsAppDocumentTransport,
    WhatsAppMediaError,
    WhatsAppPdfMediaFetcher,
    WhatsAppPreSendError,
    WhatsAppTextTransport,
)
from predylics.whatsapp.events import Incoming, Receipt, normalize
from predylics.whatsapp.smoke import run_smoke
from predylics.whatsapp.status import resolve_message_status

FAKE_TOKEN = "EAAG-test-token-never-logged"


def _cloud_settings(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Settings:
    defaults = {
        "WHATSAPP_ACCESS_TOKEN": FAKE_TOKEN,
        "WHATSAPP_PHONE_NUMBER_ID": "555000111",
        "WHATSAPP_BUSINESS_ACCOUNT_ID": "999000111",
        "WHATSAPP_APP_SECRET": "test-app-secret",
        "WHATSAPP_VERIFY_TOKEN": "test-verify-token",
        "WHATSAPP_API_VERSION": "v22.0",
        "WHATSAPP_WEBHOOK_BASE_URL": "https://webhooks.example.test",
        "MESSAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        monkeypatch.setenv(k, v)
    return Settings()


def test_cloud_configuration_validation_and_clear_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _cloud_settings(monkeypatch)
    cfg.require_cloud_api()
    assert cfg.effective_orders_phone_id == "555000111"
    assert cfg.effective_medical_phone_id == "555000111"
    assert FAKE_TOKEN not in repr(cfg)

    # Non-HTTPS webhook URL must be rejected.
    with pytest.raises(ValidationError, match="HTTPS"):
        _cloud_settings(monkeypatch, WHATSAPP_WEBHOOK_BASE_URL="http://insecure.example.test")

    # Invalid API version must be rejected.
    with pytest.raises(ValidationError):
        _cloud_settings(
            monkeypatch,
            WHATSAPP_WEBHOOK_BASE_URL="https://webhooks.example.test",
            WHATSAPP_API_VERSION="22.0",
        )

    # Missing access token reports clear error on require_cloud_api().
    monkeypatch.delenv("WHATSAPP_ACCESS_TOKEN")
    monkeypatch.setenv("WHATSAPP_API_VERSION", "v22.0")
    incomplete = Settings()
    with pytest.raises(ValueError, match="WHATSAPP_ACCESS_TOKEN"):
        incomplete.require_cloud_api()


def test_payload_parsing_single_number_timestamps_profile_ignored_and_statuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _cloud_settings(monkeypatch)
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "555000111"},
                                "contacts": [
                                    {"profile": {"name": "Forged P01"}, "wa_id": "33611111111"}
                                ],
                                "messages": [
                                    {
                                        "id": "wamid.txt1",
                                        "from": "33611111111",
                                        "timestamp": "1734800000",
                                        "type": "text",
                                        "text": {"body": "7 m2 STD"},
                                    },
                                    {
                                        "id": "wamid.aud1",
                                        "from": "33611111111",
                                        "timestamp": "1734800005",
                                        "type": "audio",
                                        "audio": {
                                            "id": "media_aud_1",
                                            "mime_type": "audio/ogg; codecs=opus",
                                            "voice": True,
                                        },
                                    },
                                    {
                                        "id": "wamid.pdf1",
                                        "from": "33611111111",
                                        "timestamp": "1734800010",
                                        "type": "document",
                                        "document": {
                                            "id": "media_pdf_1",
                                            "mime_type": "application/pdf",
                                            "filename": "bilan-P01.pdf",
                                        },
                                    },
                                    {
                                        "id": "wamid.img_ignored",
                                        "from": "33611111111",
                                        "type": "document",
                                        "document": {
                                            "id": "media_doc_ignored",
                                            "mime_type": "image/png",
                                        },
                                    },
                                ],
                                "statuses": [
                                    {
                                        "id": "wamid.out1",
                                        "status": "sent",
                                        "timestamp": "1734800011",
                                    },
                                    {
                                        "id": "wamid.out2",
                                        "status": "failed",
                                        "errors": [{"code": 131047, "title": "private"}],
                                    },
                                ],
                            },
                        }
                    ]
                }
            ],
        }
    ).encode()

    events = normalize(raw, cfg)
    incoming = [e for e in events if isinstance(e, Incoming)]
    receipts = [e for e in events if isinstance(e, Receipt)]

    assert len(incoming) == 3
    assert incoming[0].workflow == "orders" and incoming[0].kind == "text"
    assert incoming[0].timestamp == "1734800000"
    assert incoming[1].workflow == "orders" and incoming[1].kind == "audio"
    assert incoming[1].mime_type == "audio/ogg; codecs=opus"
    assert incoming[2].workflow == "prescriptions" and incoming[2].kind == "document"
    assert incoming[2].filename == "bilan-P01.pdf"
    # Profile name is never carried as identity.
    assert "Forged" not in incoming[2].model_dump_json()

    assert len(receipts) == 2
    assert receipts[0].status == "sent" and receipts[0].timestamp == "1734800011"
    assert receipts[1].status == "failed" and receipts[1].error_code == 131047


@pytest.mark.parametrize(
    ("outbox_state", "receipts", "expected"),
    [
        ("pending", set(), "pending"),
        ("dispatching", set(), "dispatching"),
        ("accepted", set(), "accepted"),
        ("accepted", {"sent"}, "sent"),
        ("accepted", {"sent", "delivered"}, "delivered"),
        ("accepted", {"sent", "delivered", "read"}, "read"),
        ("accepted", {"failed"}, "failed"),
        ("unknown", set(), "unknown"),
        ("unknown", {"delivered"}, "delivered"),
        ("unknown", {"read"}, "read"),
        ("unknown", {"failed"}, "failed"),
    ],
)
def test_message_status_distinguishes_accepted_sent_delivered_read_failed_unknown(
    outbox_state: str, receipts: set[str], expected: str
) -> None:
    assert resolve_message_status(outbox_state, receipts) == expected


@pytest.mark.asyncio
async def test_client_send_text_error_classification_and_rate_limit() -> None:
    responses: list[httpx.Response | Exception] = [
        httpx.Response(200, json={"messages": [{"id": "wamid.ok.1"}]}),
        httpx.Response(429, headers={"Retry-After": "12"}, json={"error": {"code": 80007}}),
        httpx.Response(401, json={"error": {"message": "Invalid OAuth"}}),
        httpx.Response(503, json={"error": {"message": "Temporarily unavailable"}}),
        httpx.ReadTimeout("timed out after request left client"),
        httpx.ConnectError("refused before sending"),
        httpx.Response(200, json={"messages": []}),
    ]
    seen_headers: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(request.headers))
        nxt = responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    client = WhatsAppCloudClient(
        access_token=FAKE_TOKEN,
        api_version="v22.0",
        transport=httpx.MockTransport(handler),
    )

    msg_id = await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert msg_id == "wamid.ok.1"
    assert seen_headers[0]["authorization"] == f"Bearer {FAKE_TOKEN}"

    with pytest.raises(WhatsAppPreSendError) as rate_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert isinstance(rate_err.value, NotSent)
    assert rate_err.value.reason_code == "rate_limited"
    assert rate_err.value.retry_after == 12.0

    with pytest.raises(WhatsAppPreSendError) as auth_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert isinstance(auth_err.value, NotSent)
    assert auth_err.value.reason_code == "auth_error"

    with pytest.raises(WhatsAppAmbiguousError) as srv_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert not isinstance(srv_err.value, NotSent)

    with pytest.raises(WhatsAppAmbiguousError) as timeout_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert not isinstance(timeout_err.value, NotSent)

    with pytest.raises(WhatsAppPreSendError) as conn_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert isinstance(conn_err.value, NotSent)

    with pytest.raises(WhatsAppAmbiguousError) as missing_id_err:
        await client.send_text("555", recipient_whatsapp_id="33600000001", text="Bonjour")
    assert missing_id_err.value.reason_code == "missing_provider_message_id"


@pytest.mark.asyncio
async def test_client_media_download_validation_and_ssrf_protection() -> None:
    pdf_bytes = b"%PDF-1.4\nhello\n%%EOF\n"
    pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/evil_host"):
            return httpx.Response(
                200,
                json={
                    "url": "https://attacker.example.com/steal-token",
                    "mime_type": "application/pdf",
                    "file_size": 100,
                },
            )
        if path.endswith("/wrong_mime"):
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1",
                    "mime_type": "text/html",
                    "file_size": 100,
                },
            )
        if path.endswith("/too_big"):
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=2",
                    "mime_type": "application/pdf",
                    "file_size": 999_999,
                },
            )
        if path.endswith("/bad_sha"):
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=3",
                    "mime_type": "application/pdf",
                    "file_size": len(pdf_bytes),
                    "sha256": "0" * 64,
                },
            )
        if path.endswith("/good_pdf"):
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=4",
                    "mime_type": "application/pdf",
                    "file_size": len(pdf_bytes),
                    "sha256": pdf_sha,
                },
            )
        if request.url.host == "lookaside.fbsbx.com":
            return httpx.Response(200, content=pdf_bytes)
        return httpx.Response(404)

    client = WhatsAppCloudClient(access_token=FAKE_TOKEN, transport=httpx.MockTransport(handler))
    fetcher = WhatsAppPdfMediaFetcher(client, max_bytes=1024)

    assert await fetcher.fetch_pdf("555", "good_pdf") == pdf_bytes

    with pytest.raises(MediaFetchError, match="untrusted_media_host"):
        await fetcher.fetch_pdf("555", "evil_host")

    with pytest.raises(MediaFetchError, match="unsupported_media_type"):
        await fetcher.fetch_pdf("555", "wrong_mime")

    with pytest.raises(MediaFetchError, match="file_too_large"):
        await fetcher.fetch_pdf("555", "too_big")

    with pytest.raises(MediaFetchError, match="media_digest_mismatch"):
        await fetcher.fetch_pdf("555", "bad_sha")

    with pytest.raises(WhatsAppMediaError, match="unsafe_media_id"):
        await client.get_media_metadata("../traversal")


@pytest.mark.asyncio
async def test_document_and_text_transport_adapters_upload_and_send() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "uploaded_media_42"})
        if request.url.path.endswith("/messages"):
            body = json.loads(request.content)
            if body["type"] == "document":
                assert body["document"]["id"] == "uploaded_media_42"
                assert body["to"] == "33600000001"
                return httpx.Response(200, json={"messages": [{"id": "wamid.doc.42"}]})
            assert body["type"] == "text"
            return httpx.Response(200, json={"messages": [{"id": "wamid.txt.42"}]})
        return httpx.Response(404)

    client = WhatsAppCloudClient(access_token=FAKE_TOKEN, transport=httpx.MockTransport(handler))
    text_transport = WhatsAppTextTransport(client)
    doc_transport = WhatsAppDocumentTransport(client)

    from uuid import uuid4

    txt_id = await text_transport.send(
        "555",
        Reply(inbox_id=uuid4(), action_key="reply:1", recipient="33600000001", text="Devis 1"),
    )
    assert txt_id == "wamid.txt.42"

    doc_id = await doc_transport.send_document(
        DocumentDispatch(
            delivery_id=uuid4(),
            inbox_id=uuid4(),
            action_key="release:1",
            business_id="555",
            recipient_e164="+33600000001",
            recipient_whatsapp_id="33600000001",
            document_bytes=b"%PDF-1.4\n%%EOF\n",
            document_sha256="a" * 64,
        )
    )
    assert doc_id == "wamid.doc.42"
    assert calls == [
        ("POST", "/v22.0/555/messages"),
        ("POST", "/v22.0/555/media"),
        ("POST", "/v22.0/555/messages"),
    ]


@pytest.mark.asyncio
async def test_audio_validation_and_transcriber_preserves_metadata_and_handles_failure() -> None:
    ogg_bytes = b"OggS" + b"\x00" * 24 + b"OpusHead" + b"\x00" * 32
    assert validate_audio_bytes(ogg_bytes, "audio/ogg; codecs=opus", max_bytes=1024) == "ogg"
    with pytest.raises(ValueError, match="Expected Ogg Opus"):
        validate_audio_bytes(b"not-ogg", "audio/ogg", max_bytes=1024)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/voice_ok"):
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/audio/1",
                    "mime_type": "audio/ogg; codecs=opus",
                    "file_size": len(ogg_bytes),
                },
            )
        if request.url.host == "lookaside.fbsbx.com":
            return httpx.Response(200, content=ogg_bytes)
        return httpx.Response(404)

    client = WhatsAppCloudClient(access_token=FAKE_TOKEN, transport=httpx.MockTransport(handler))

    async def fake_decode(data: bytes, fmt: str) -> bytes:
        assert fmt == "ogg"
        return b"RIFF-fake-wav"

    transcriber = WhatsAppAudioTranscriber(
        client,
        recognize=lambda wav: TranscriptionResult(
            text="Il me faut sept mètres carrés de plaques standard",
            source="faster_whisper",
            confidence=0.94,
        ),
        decoder=fake_decode,
    )
    result = await transcriber("voice_ok")
    assert result is not None
    assert "sept mètres carrés" in result.text
    assert result.source == "faster_whisper"
    assert result.confidence == 0.94

    # Unavailable media returns None safely without raising.
    assert await transcriber("missing_voice") is None


@pytest.mark.asyncio
async def test_smoke_test_requires_opt_in_and_never_sends_without_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _cloud_settings(monkeypatch, WHATSAPP_TEST_RECIPIENT="+33600000099")
    code, dry = await run_smoke(send=False)
    assert code == 0 and dry["status"] == "dry_run_ok"
    assert FAKE_TOKEN not in json.dumps(dry)

    code2, blocked = await run_smoke(send=True)
    assert code2 == 2 and blocked["status"] == "opt_in_required"
