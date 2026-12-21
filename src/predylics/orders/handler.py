"""Prepare outside the transaction, then commit the PIOLET result with inbox completion."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.ai.provider import OrderProvider
from predylics.messaging.envelopes import Envelopes, Reply
from predylics.messaging.models import Inbox, Outbox
from predylics.messaging.processing import Apply
from predylics.orders.interpretation import Transcribe, interpret
from predylics.orders.models import Conversation, Order, Quote
from predylics.orders.service import respond
from predylics.whatsapp.events import Incoming


async def prepare_order(
    event: Incoming,
    *,
    transcribe: Transcribe | None = None,
    provider: OrderProvider | None = None,
    budget: float = 20,
) -> Apply:
    request = await interpret(event, provider=provider, transcribe=transcribe, budget=budget)

    async def apply(db: AsyncSession, item: Inbox, codec: Envelopes) -> None:
        answer = await respond(db, item, request)
        if answer.order_id:
            # reserve_quote has already inserted the one allowed confirmation intent.
            key = f"order-confirmed:{answer.order_id}"
            intent = (
                await db.scalars(
                    select(Outbox).where(Outbox.action_key == key, Outbox.inbox_id == item.id)
                )
            ).one()
        else:
            key = f"quote:{answer.quote_id}" if answer.quote_id else f"reply:{item.id}"
            intent = Outbox(inbox_id=item.id, action_key=key)
            db.add(intent)
        intent.encrypted_payload = codec.seal(
            Reply(inbox_id=item.id, action_key=key, recipient=event.sender, text=answer.text)
        )

    return apply


async def current_order_reply(db: AsyncSession, item: Outbox, source: Inbox) -> bool:
    """Do not send a superseded quote or another conversation's order."""
    action, _, reference = item.action_key.partition(":")
    if source.workflow != "orders" or action not in {"quote", "order-confirmed"}:
        return False
    try:
        identifier = UUID(reference)
    except ValueError:
        return False
    query = (
        select(Quote.id)
        .join(Conversation)
        .where(
            Conversation.business_id == source.business_id,
            Conversation.sender_key == source.sender_key,
        )
    )
    if action == "quote":
        query = query.where(
            Quote.id == identifier,
            Quote.state == "open",
            Quote.version == Conversation.last_version,
        )
    else:
        query = query.join(Order, Order.quote_id == Quote.id).where(
            Order.id == identifier, Quote.state == "confirmed"
        )
    return await db.scalar(query) is not None
