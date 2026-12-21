"""Insert missing catalogue and inventory rows without changing existing balances."""

import asyncio
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.orders.models import Inventory, Product

CATALOGUE = (
    ("STD", "Standard", Decimal("3"), 920, 40),
    ("HYD", "Hydrofuge grand format", Decimal("3"), 1480, 12),
    ("MINI", "Hydrofuge compacte", Decimal("1.5"), 890, 20),
)


async def seed_catalogue(session: AsyncSession) -> None:
    products = [
        dict(sku=sku, name=name, area_m2=area, price_cents=price)
        for sku, name, area, price, _ in CATALOGUE
    ]
    inventory = [dict(sku=sku, available=stock) for sku, _, _, _, stock in CATALOGUE]
    await session.execute(
        insert(Product).values(products).on_conflict_do_nothing(index_elements=["sku"])
    )
    await session.execute(
        insert(Inventory).values(inventory).on_conflict_do_nothing(index_elements=["sku"])
    )


async def main() -> None:
    engine = create_engine(Settings())
    try:
        async with AsyncSession(engine) as session, session.begin():
            await seed_catalogue(session)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
