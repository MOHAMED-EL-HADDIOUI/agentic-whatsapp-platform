import asyncio
import hmac
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from main import create_app
from predylics.config import Settings
from predylics.messaging.dispatch import NotSent, RecordingTransport, dispatch_one
from predylics.messaging.envelopes import Envelopes
from predylics.messaging.ingress import persist_batch
from predylics.messaging.models import Inbox, Outbox, StatusReceipt
from predylics.messaging.processing import Sessions, claim, complete, process_one
from predylics.orders.handler import prepare_order
from predylics.whatsapp.events import Incoming, Receipt
from predylics.worker import simulate_medical

pytestmark = pytest.mark.asyncio
HANDLERS = {"orders": prepare_order, "prescriptions": simulate_medical}


def message(key: str, sender: str = "123") -> Incoming:
    return Incoming(
        business_id="100",
        sender=sender,
        workflow="orders",
        provider_id=key,
        kind="text",
        content="private order",
    )


async def enqueue(sessions: Sessions, config: Settings, *messages: Incoming | Receipt) -> None:
    async with sessions.begin() as db:
        await persist_batch(db, list(messages), Envelopes(config))


async def test_signed_batch_to_recording_transport(sessions: Sessions, messaging: Settings) -> None:
    app = create_app(messaging)
    order = {"id": "msg1", "from": "12345", "type": "text", "text": {"body": "private order"}}
    audio = {"id": "msg2", "from": "12345", "type": "audio", "audio": {"id": "private audio"}}
    pdf = {
        "id": "msg3",
        "from": "12345",
        "type": "document",
        "document": {"mime_type": "application/pdf", "id": "private pdf"},
    }
    changes = [
        {"field": "messages", "value": {"metadata": {"phone_number_id": number}, "messages": items}}
        for number, items in [("100", [order, audio, pdf]), ("200", [pdf, order]), ("999", [order])]
    ]
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": changes[:1]}, {"changes": changes[1:]}],
        }
    ).encode()
    digest = hmac.digest(b"test-signature-secret", body, "sha256").hex()
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions
        for _ in range(2):
            result = await client.post(
                "/webhooks/whatsapp",
                content=body,
                headers={"X-Hub-Signature-256": "sha256=" + digest},
            )
            assert result.status_code == 200
    async with sessions() as db:
        rows = (await db.scalars(select(Inbox).order_by(Inbox.ordinal))).all()
        assert [i.provider_message_id for i in rows] == ["msg1", "msg2", "msg3"]
        assert [i.workflow for i in rows] == ["orders", "orders", "prescriptions"]
        assert rows[0].sender_key != "12345" and rows[0].sender_key != rows[2].sender_key
        assert all(i.encrypted_payload and b"private" not in i.encrypted_payload for i in rows)
    for _ in range(3):
        assert await process_one(sessions, messaging, HANDLERS)
    assert not await process_one(sessions, messaging, HANDLERS)
    transport = RecordingTransport()
    results = await asyncio.gather(
        *(dispatch_one(sessions, messaging, transport) for _ in range(2))
    )
    assert any(results)
    while await dispatch_one(sessions, messaging, transport):
        pass
    assert set(transport.recorded) == {rows[0].id, rows[1].id}
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Outbox)) == 2
        assert all(i.encrypted_payload is None for i in await db.scalars(select(Inbox)))
        assert all(
            i.state == "accepted" and i.attempts == 1 for i in await db.scalars(select(Outbox))
        )


async def test_expired_lease_fences_stale_worker(sessions: Sessions, messaging: Settings) -> None:
    await enqueue(sessions, messaging, message("first"), message("second"))
    async with sessions.begin() as db:
        original = await claim(db, messaging)
        assert original and original.lease_token
    async with sessions.begin() as db:
        assert await claim(db, messaging) is None
        await db.execute(
            update(Inbox)
            .where(Inbox.id == original.id)
            .values(lease_until=datetime.now(UTC) - timedelta(seconds=10))
        )
    async with sessions.begin() as db:
        recovered = await claim(db, messaging)
        assert recovered and recovered.id == original.id and recovered.lease_token
        assert recovered.attempts == 2
    async with sessions.begin() as db:
        assert not await complete(db, original.id, original.lease_token, desired="done")
        assert await complete(db, recovered.id, recovered.lease_token, desired="done")
    assert await process_one(sessions, messaging, HANDLERS)


async def test_explicit_retry_then_uncertain_result(
    sessions: Sessions, messaging: Settings
) -> None:
    await enqueue(sessions, messaging, message("one"))
    assert await process_one(sessions, messaging, HANDLERS)
    transport = AsyncMock()
    transport.send.side_effect = [NotSent(), TimeoutError()]
    assert await dispatch_one(sessions, messaging, transport)
    async with sessions.begin() as db:
        row = (await db.scalars(select(Outbox))).one()
        assert row.state == "pending" and row.attempts == 1
        assert row.next_attempt_at > row.created_at
        row.next_attempt_at = row.created_at
    assert await dispatch_one(sessions, messaging, transport)
    assert not await dispatch_one(sessions, messaging, transport)
    assert transport.send.await_count == 2
    async with sessions() as db:
        assert await db.scalar(select(Outbox.state)) == "unknown"


async def test_crash_after_claim_never_resends(sessions: Sessions, messaging: Settings) -> None:
    await enqueue(sessions, messaging, message("one"))
    await process_one(sessions, messaging, HANDLERS)
    async with sessions.begin() as db:
        await db.execute(update(Outbox).values(state="dispatching", dispatch_until=func.now()))
    transport = RecordingTransport()
    assert await dispatch_one(sessions, messaging, transport)
    assert not await dispatch_one(sessions, messaging, transport)
    assert not transport.recorded
    async with sessions() as db:
        assert await db.scalar(select(Outbox.state)) == "unknown"


async def test_status_before_acceptance_and_replays(
    sessions: Sessions, messaging: Settings
) -> None:
    early = Receipt(business_id="100", provider_id="provider", status="delivered")
    late = early.model_copy(update={"status": "sent"})
    await enqueue(sessions, messaging, message("one"), early, early)
    await process_one(sessions, messaging, HANDLERS)
    transport = AsyncMock()
    transport.send.return_value = "provider"
    assert await dispatch_one(sessions, messaging, transport)
    await enqueue(sessions, messaging, late, late)
    async with sessions() as db:
        assert await db.scalar(select(Outbox.state)) == "delivered"
        assert await db.scalar(select(func.count()).select_from(StatusReceipt)) == 2
        assert await db.scalar(select(func.count()).select_from(Inbox)) == 1


async def test_ciphertext_cannot_change_recipients(sessions: Sessions, messaging: Settings) -> None:
    await enqueue(sessions, messaging, message("one"), message("two", "987"))
    async with sessions.begin() as db:
        a, b = (await db.scalars(select(Inbox))).all()
        a.encrypted_payload, b.encrypted_payload = b.encrypted_payload, a.encrypted_payload
    for _ in range(2):
        assert await process_one(sessions, messaging, HANDLERS)
    async with sessions() as db:
        assert set(await db.scalars(select(Inbox.state))) == {"failed"}
        assert await db.scalar(select(Outbox.id)) is None


async def test_processing_backoff_and_limit(sessions: Sessions, messaging: Settings) -> None:
    await enqueue(sessions, messaging, message("first"), message("second"))
    handler = AsyncMock(side_effect=ConnectionError())
    handlers = {"orders": handler}
    config = messaging.model_copy(update={"worker_max_attempts": 2})
    assert await process_one(sessions, config, handlers)
    async with sessions.begin() as db:
        first = (await db.scalars(select(Inbox).order_by(Inbox.ordinal))).first()
        assert first and first.state == "pending"
        assert first.next_attempt_at > first.created_at and first.encrypted_payload
        first.next_attempt_at = first.created_at
    assert await process_one(sessions, config, handlers)
    assert handler.await_count == 2
    async with sessions() as db:
        failed = await db.get_one(Inbox, first.id)
        assert failed.state == "failed" and failed.encrypted_payload is None
    assert await process_one(sessions, messaging, HANDLERS)


async def test_parallel_inbox_claims_are_per_thread(
    sessions: Sessions, messaging: Settings
) -> None:
    await enqueue(sessions, messaging, message("a"), message("b"), message("c", "555"))

    async def take() -> str | None:
        async with sessions.begin() as db:
            item = await claim(db, messaging)
            return item.provider_message_id if item else None

    assert set(await asyncio.gather(take(), take(), take())) == {"a", "c", None}
