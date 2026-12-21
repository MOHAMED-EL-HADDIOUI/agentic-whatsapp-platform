from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.messaging.envelopes import Envelopes
from predylics.messaging.models import Inbox, Outbox, StatusReceipt
from predylics.prescriptions.models import Delivery
from predylics.whatsapp.events import Incoming, Receipt


async def lock_key(db: AsyncSession, key: str) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))


async def reconcile(db: AsyncSession, business: str, provider_id: str) -> None:
    """Apply terminal status monotonically, including receipts preceding acceptance."""
    item = await db.scalar(
        select(Outbox)
        .join(Inbox)
        .where(Inbox.business_id == business, Outbox.provider_message_id == provider_id)
        .with_for_update(of=Outbox)
    )
    if item is None or item.state == "delivered":
        return
    states = set(
        await db.scalars(
            select(StatusReceipt.status).where(
                StatusReceipt.business_id == business,
                StatusReceipt.provider_message_id == provider_id,
            )
        )
    )
    if states & {"read", "delivered"}:
        item.state = "delivered"
    elif "failed" in states:
        item.state = "failed"

    delivery = await db.scalar(
        select(Delivery).where(Delivery.outbox_id == item.id).with_for_update()
    )
    if delivery is not None:
        if states & {"read", "delivered"} and delivery.status == "UNKNOWN":
            delivery.status = "SENT"
            delivery.sent_at = delivery.sent_at or datetime.now(UTC)
            delivery.failure_reason = None
        elif "failed" in states and not (states & {"read", "delivered"}):
            delivery.status = "FAILED"
            delivery.failure_reason = "provider_delivery_failed"


async def persist_batch(
    db: AsyncSession, events: list[Incoming | Receipt], codec: Envelopes
) -> None:
    # Order locks consistently across overlapping batches. Preserve message order within a batch.
    keys = {
        "thread:" + codec.sender_key(e.business_id, e.sender)
        if isinstance(e, Incoming)
        else "receipt:" + e.provider_id
        for e in events
    }
    for key in sorted(keys):
        await lock_key(db, key)
    for event in events:
        if isinstance(event, Incoming):
            await db.execute(
                insert(Inbox)
                .values(
                    business_id=event.business_id,
                    provider_message_id=event.provider_id,
                    sender_key=codec.sender_key(event.business_id, event.sender),
                    workflow=event.workflow,
                    encrypted_payload=codec.seal(event),
                )
                .on_conflict_do_nothing(index_elements=["business_id", "provider_message_id"])
            )
        else:
            await db.execute(
                insert(StatusReceipt)
                .values(
                    business_id=event.business_id,
                    provider_message_id=event.provider_id,
                    status=event.status,
                )
                .on_conflict_do_nothing()
            )
            await reconcile(db, event.business_id, event.provider_id)
