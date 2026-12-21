"""Only a definite pre-send failure can be automatically retried."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import exists, func, select
from sqlalchemy.orm import aliased

from predylics.config import Settings
from predylics.messaging.envelopes import Envelopes, Reply
from predylics.messaging.ingress import lock_key, reconcile
from predylics.messaging.models import Inbox, Outbox
from predylics.messaging.processing import Sessions, audit, backoff
from predylics.orders.handler import current_order_reply


class NotSent(Exception):
    """The transport guarantees the request never left this process."""


class Transport(Protocol):
    async def send(self, business: str, reply: Reply) -> str: ...


class RecordingTransport:
    """Offline simulator. Retain opaque IDs only and bound memory use."""

    def __init__(self) -> None:
        self.recorded: dict[UUID, str] = {}

    async def send(self, business: str, reply: Reply) -> str:
        provider_id = f"fake-{uuid4()}"
        if len(self.recorded) >= 1024:
            self.recorded.pop(next(iter(self.recorded)))
        self.recorded[reply.inbox_id] = provider_id
        return provider_id


async def dispatch_one(sessions: Sessions, config: Settings, transport: Transport) -> bool:
    codec = Envelopes(config)
    async with sessions.begin() as db:
        expired = await db.scalar(
            select(Outbox)
            .join(Inbox)
            .where(
                Inbox.workflow == "orders",
                Outbox.state == "dispatching",
                Outbox.dispatch_until <= func.now(),
            )
            .limit(1)
            .with_for_update(of=Outbox, skip_locked=True)
        )
        if expired:
            expired.state = "unknown"
            expired.dispatch_until = expired.encrypted_payload = None
            db.add(audit(expired.inbox_id, "dispatch", "unknown"))
            return True

        earlier, source = aliased(Outbox), aliased(Inbox)
        blocked = exists().where(
            source.id == earlier.inbox_id,
            source.business_id == Inbox.business_id,
            source.sender_key == Inbox.sender_key,
            earlier.ordinal < Outbox.ordinal,
            earlier.state.in_(("pending", "dispatching", "unknown")),
        )
        # Medical release intents stay out of the order text dispatcher.
        row = (
            await db.execute(
                select(Outbox, Inbox)
                .join(Inbox)
                .where(
                    Inbox.workflow == "orders",
                    Outbox.state == "pending",
                    Outbox.next_attempt_at <= func.now(),
                    Outbox.encrypted_payload.is_not(None),
                    ~blocked,
                )
                .order_by(Outbox.ordinal)
                .limit(1)
                .with_for_update(of=Outbox, skip_locked=True)
            )
        ).first()
        if row is None:
            return False
        item, source_row = row
        business = source_row.business_id
        try:
            reply = Reply.model_validate_json(codec.cipher.decrypt(item.encrypted_payload))
            if (
                reply.inbox_id != item.inbox_id
                or reply.action_key != item.action_key
                or source_row.workflow != "orders"
                or codec.sender_key(business, reply.recipient) != source_row.sender_key
                or business
                != (
                    config.effective_orders_phone_id
                    if source_row.workflow == "orders"
                    else config.effective_medical_phone_id
                )
            ):
                raise ValueError("Invalid outbound route")
        except Exception:
            item.state = "failed"
            item.encrypted_payload = None
            db.add(audit(item.inbox_id, "dispatch", "invalid"))
            return True
        if item.action_key != f"reply:{item.inbox_id}" and not await current_order_reply(
            db, item, source_row
        ):
            item.state = "failed"
            item.encrypted_payload = None
            db.add(audit(item.inbox_id, "dispatch", "obsolete"))
            return True
        item.attempts += 1
        item.state = "dispatching"
        item.dispatch_until = datetime.now(UTC) + timedelta(seconds=config.worker_lease_seconds)
        db.add(audit(item.inbox_id, "dispatch", "claimed"))

    provider_id = None
    try:
        async with asyncio.timeout(config.worker_lease_seconds):
            provider_id = await transport.send(business, reply)
        state = "accepted" if provider_id else "unknown"
    except NotSent:
        state = "pending" if item.attempts < config.worker_max_attempts else "failed"
    except Exception:
        state = "unknown"

    async with sessions.begin() as db:
        if provider_id:
            await lock_key(db, "receipt:" + provider_id)
        current = await db.get_one(Outbox, item.id, with_for_update=True)
        if current.state != "dispatching" or current.attempts != item.attempts:
            return True
        current.state = state
        current.provider_message_id = provider_id
        current.dispatch_until = None
        if state == "pending":
            current.next_attempt_at = backoff(current.attempts)
        else:
            current.encrypted_payload = None
        if provider_id:
            await db.flush()
            await reconcile(db, business, provider_id)
        db.add(audit(item.inbox_id, "dispatch", current.state))
    return True
