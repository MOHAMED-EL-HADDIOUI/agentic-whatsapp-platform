"""Transaction-scoped writes. The caller must use session.begin() and authenticate the thread."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.messaging.models import Inbox, Outbox
from predylics.orders.models import Conversation, Inventory, Order, Product, Quote, Reservation


async def reserve_quote(session: AsyncSession, *, inbox_id: UUID, version: int) -> UUID | None:
    """Persist an explicitly confirmed offer. Return no ID for stale or rejected requests."""
    message = await session.get(Inbox, inbox_id)
    if message is None or message.workflow != "orders":
        return None
    thread = await session.scalar(
        select(Conversation)
        .where(
            Conversation.business_id == message.business_id,
            Conversation.sender_key == message.sender_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if thread is None or thread.last_version != version:
        return None
    quote = await session.scalar(
        select(Quote)
        .where(Quote.conversation_id == thread.id, Quote.version == version, Quote.state == "open")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if quote is None:
        return None
    price = await session.scalar(
        select(Product.price_cents).where(Product.sku == quote.sku).with_for_update(read=True)
    )
    if price != quote.unit_cents:
        quote.state = "superseded"
        return None
    remaining = await session.scalar(
        update(Inventory)
        .where(Inventory.sku == quote.sku, Inventory.available >= quote.quantity)
        .values(available=Inventory.available - quote.quantity)
        .returning(Inventory.available)
    )
    if remaining is None:
        quote.state = "unavailable"
        return None
    quote.state = "confirmed"
    order = Order(quote_id=quote.id)
    session.add(order)
    await session.flush()
    session.add_all(
        [
            Reservation(order_id=order.id),
            Outbox(inbox_id=inbox_id, action_key=f"order-confirmed:{order.id}"),
            AuditEvent(
                correlation_id=inbox_id,
                actor_role="customer",
                action="reserve",
                outcome="confirmed",
                resource_id=order.id,
                version=version,
            ),
        ]
    )
    await session.flush()
    return order.id
