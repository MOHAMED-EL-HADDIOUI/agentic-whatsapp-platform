import asyncio
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from predylics.audit.models import AuditEvent
from predylics.messaging.models import Inbox, Outbox
from predylics.orders.models import Conversation, Inventory, Order, Product, Quote, Reservation
from predylics.orders.persistence import reserve_quote
from predylics.orders.seed import seed_catalogue

pytestmark = pytest.mark.asyncio
type Sessions = async_sessionmaker[AsyncSession]


async def offer(db: AsyncSession, sender: str, quantity: int = 5) -> tuple[UUID, UUID]:
    thread = Conversation(business_id="shop", sender_key=sender, last_version=2)
    event = Inbox(
        business_id="shop", sender_key=sender, provider_message_id=sender, workflow="orders"
    )
    db.add_all([thread, event])
    await db.flush()
    db.add_all(
        [
            Quote(
                conversation_id=thread.id,
                version=1,
                sku="STD",
                quantity=3,
                unit_cents=920,
                state="superseded",
            ),
            Quote(
                conversation_id=thread.id, version=2, sku="HYD", quantity=quantity, unit_cents=1480
            ),
        ]
    )
    await db.flush()
    return thread.id, event.id


async def test_catalogue_reseed_and_quote_totals(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        await seed_catalogue(db)
        _, event = await offer(db, "a")
        assert (await db.scalars(select(Quote.total_cents).order_by(Quote.version))).all() == [
            2760,
            7400,
        ]
        assert await reserve_quote(db, inbox_id=event, version=1) is None
        assert await reserve_quote(db, inbox_id=event, version=2)
        await seed_catalogue(db)
        assert dict((await db.execute(select(Inventory.sku, Inventory.available))).all()) == {
            "STD": 40,
            "HYD": 7,
            "MINI": 20,
        }
        mini = await db.get_one(Product, "MINI")
        assert (mini.area_m2, mini.price_cents) == (Decimal("1.5"), 890)


@pytest.mark.parametrize("same_quote", [True, False])
async def test_competing_confirmations(sessions: Sessions, same_quote: bool) -> None:
    async with sessions.begin() as db:
        await seed_catalogue(db)
        _, first = await offer(db, "a", 8)
        if same_quote:
            repeat = Inbox(
                business_id="shop", sender_key="a", provider_message_id="retry", workflow="orders"
            )
            db.add(repeat)
            await db.flush()
            second = repeat.id
        else:
            _, second = await offer(db, "b", 8)

    async def confirm(inbox_id: UUID) -> UUID | None:
        async with sessions.begin() as db:
            return await reserve_quote(db, inbox_id=inbox_id, version=2)

    results = await asyncio.gather(confirm(first), confirm(second))
    assert results.count(None) == 1
    async with sessions() as db:
        assert (await db.get_one(Inventory, "HYD")).available == 4
        for model in (Order, Reservation, Outbox, AuditEvent):
            assert await db.scalar(select(func.count()).select_from(model)) == 1


async def test_rollback_and_changed_price(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        await seed_catalogue(db)
        _, event = await offer(db, "a")
    with pytest.raises(RuntimeError, match="abort"):
        async with sessions.begin() as db:
            assert await reserve_quote(db, inbox_id=event, version=2)
            raise RuntimeError("abort")
    async with sessions.begin() as db:
        assert (await db.get_one(Inventory, "HYD")).available == 12
        assert await db.scalar(select(Order.id)) is None
        assert await db.scalar(select(Outbox.id)) is None
        await db.execute(update(Product).where(Product.sku == "HYD").values(price_cents=1800))
        assert await reserve_quote(db, inbox_id=event, version=2) is None
        assert await db.scalar(select(Quote.state).where(Quote.version == 2)) == "superseded"


async def test_database_rejects_invalid_stock_and_multiple_offers(sessions: Sessions) -> None:
    async with sessions.begin() as db:
        await seed_catalogue(db)
        thread, _ = await offer(db, "a")
    with pytest.raises(IntegrityError, match="nonnegative_stock"):
        async with sessions.begin() as db:
            await db.execute(update(Inventory).values(available=-1))
    with pytest.raises(IntegrityError, match="immutable snapshot"):
        async with sessions.begin() as db:
            await db.execute(update(Quote).values(unit_cents=1))
    with pytest.raises(IntegrityError, match="uq_open_quote"):
        async with sessions.begin() as db:
            db.add(Quote(conversation_id=thread, version=3, sku="STD", quantity=1, unit_cents=920))
