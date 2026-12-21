"""Catalogue, immutable quote terms and stock commitments."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from predylics.db.base import Base
from predylics.db.record import Record


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("area_m2 > 0 AND area_m2 <> 'NaN'", name="positive_area"),
        CheckConstraint("price_cents > 0", name="positive_price"),
    )

    sku: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    area_m2: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    price_cents: Mapped[int]


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (CheckConstraint("available >= 0", name="nonnegative_stock"),)

    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), primary_key=True)
    available: Mapped[int]


class Conversation(Record, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("business_id", "sender_key"),
        CheckConstraint("last_version >= 0", name="nonnegative_version"),
    )

    business_id: Mapped[str] = mapped_column(String(128))
    sender_key: Mapped[str] = mapped_column(String(128))
    last_version: Mapped[int] = mapped_column(server_default="0")
    draft: Mapped[dict[str, str] | None] = mapped_column(JSONB(none_as_null=True))


class Quote(Record, Base):
    __tablename__ = "quotes"
    __table_args__ = (
        UniqueConstraint("conversation_id", "version"),
        Index(
            "uq_open_quote", "conversation_id", unique=True, postgresql_where=text("state = 'open'")
        ),
        CheckConstraint("version > 0 AND quantity > 0 AND unit_cents > 0", name="positive_terms"),
        CheckConstraint(
            "state IN ('open', 'superseded', 'cancelled', 'confirmed', 'unavailable')",
            name="valid_state",
        ),
    )

    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id"))
    version: Mapped[int]
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), index=True)
    quantity: Mapped[int]
    unit_cents: Mapped[int]
    total_cents: Mapped[int] = mapped_column(BigInteger, Computed("quantity::bigint * unit_cents"))
    state: Mapped[str] = mapped_column(String(16), server_default="open")


class Order(Record, Base):
    __tablename__ = "orders"

    quote_id: Mapped[UUID] = mapped_column(ForeignKey("quotes.id"), unique=True)


class Reservation(Record, Base):
    """A full reservation uses its order's versioned quote for SKU and units."""

    __tablename__ = "reservations"

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), unique=True)
