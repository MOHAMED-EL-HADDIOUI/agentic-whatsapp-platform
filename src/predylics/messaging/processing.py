"""Claim inbound work briefly, prepare outside transactions, then fence completion."""

import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from predylics.audit.models import AuditEvent
from predylics.config import Settings
from predylics.messaging.envelopes import Envelopes, Reply
from predylics.messaging.models import Inbox, Outbox
from predylics.whatsapp.events import Incoming

type Sessions = async_sessionmaker[AsyncSession]
type Apply = Callable[[AsyncSession, Inbox, Envelopes], Awaitable[None]]
type Handler = Callable[[Incoming], Awaitable[str | Apply | None]]


def backoff(attempt: int) -> datetime:
    base = min(300.0, float(2 ** min(attempt, 9)))
    jittered = min(300.0, max(1.0, base * random.uniform(0.75, 1.25)))
    return datetime.now(UTC) + timedelta(seconds=jittered)


def audit(inbox_id: UUID, action: str, outcome: str) -> AuditEvent:
    return AuditEvent(correlation_id=inbox_id, actor_role="worker", action=action, outcome=outcome)


async def claim(db: AsyncSession, config: Settings) -> Inbox | None:
    previous = aliased(Inbox)
    blocked = exists().where(
        previous.business_id == Inbox.business_id,
        previous.sender_key == Inbox.sender_key,
        previous.ordinal < Inbox.ordinal,
        previous.state.in_(("pending", "processing")),
    )
    item = await db.scalar(
        select(Inbox)
        .where(
            ~blocked,
            or_(
                and_(Inbox.state == "pending", Inbox.next_attempt_at <= func.now()),
                and_(Inbox.state == "processing", Inbox.lease_until <= func.now()),
            ),
        )
        .order_by(Inbox.ordinal)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if item is None:
        return None
    if item.attempts >= config.worker_max_attempts:
        item.state = "failed"
        item.lease_until = item.lease_token = item.encrypted_payload = None
        db.add(audit(item.id, "process", "exhausted"))
        return item
    item.attempts += 1
    item.state = "processing"
    item.lease_token = uuid4()
    item.lease_until = datetime.now(UTC) + timedelta(seconds=config.worker_lease_seconds)
    return item


async def complete(
    db: AsyncSession, claim_id: UUID, token: UUID, *, desired: str, reply: bytes | None = None
) -> bool:
    current = await db.scalar(
        select(Inbox)
        .where(
            Inbox.id == claim_id,
            Inbox.lease_token == token,
            Inbox.lease_until > func.clock_timestamp(),
            Inbox.state == "processing",
        )
        .with_for_update()
    )
    if current is None:
        return False
    if reply is not None:
        db.add(Outbox(inbox_id=claim_id, action_key=f"reply:{claim_id}", encrypted_payload=reply))
    current.state = desired
    current.lease_until = current.lease_token = None
    if desired == "pending":
        current.next_attempt_at = backoff(current.attempts)
    else:
        current.encrypted_payload = None
    db.add(audit(claim_id, "process", desired))
    return True


async def process_one(sessions: Sessions, config: Settings, handlers: dict[str, Handler]) -> bool:
    async with sessions.begin() as db:
        item = await claim(db, config)
    if item is None:
        return False
    token = item.lease_token
    if token is None:
        return True
    codec = Envelopes(config)
    reply = None
    apply: Apply | None = None
    try:
        event = Incoming.model_validate_json(codec.cipher.decrypt(item.encrypted_payload or b""))
        orders_id = config.effective_orders_phone_id
        medical_id = config.effective_medical_phone_id
        shared_mode = bool(orders_id and orders_id == medical_id)
        if (
            event.business_id != item.business_id
            or event.provider_id != item.provider_message_id
            or event.workflow != item.workflow
            or codec.sender_key(event.business_id, event.sender) != item.sender_key
            or (item.workflow == "orders" and event.business_id != orders_id)
            or (
                item.workflow == "prescriptions"
                and not shared_mode
                and event.business_id == orders_id
            )
        ):
            raise ValueError("Inconsistent route")
        async with asyncio.timeout(config.worker_lease_seconds * 0.8):
            result = await handlers[item.workflow](event)
        if callable(result):
            apply = result
        elif result is not None:
            reply = codec.seal(
                Reply(
                    inbox_id=item.id,
                    action_key=f"reply:{item.id}",
                    recipient=event.sender,
                    text=result,
                )
            )
        desired = "done"
    except (TimeoutError, ConnectionError):
        desired = "pending" if item.attempts < config.worker_max_attempts else "failed"
    except Exception:
        # Never include message content or provider exception strings in diagnostics.
        desired = "failed"
    async with sessions.begin() as db:
        won = await complete(db, item.id, token, desired=desired, reply=reply)
        if won and desired == "done" and apply is not None:
            await apply(db, item, codec)
    return True
