"""PIOLET conversation transitions. The worker owns the surrounding transaction."""

from dataclasses import dataclass
from decimal import Decimal
from math import ceil
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.audit.models import AuditEvent
from predylics.messaging.models import Inbox, Outbox
from predylics.orders.language import Draft, Request
from predylics.orders.models import Conversation, Inventory, Product, Quote
from predylics.orders.persistence import reserve_quote


@dataclass(frozen=True)
class Answer:
    text: str
    quote_id: UUID | None = None
    order_id: UUID | None = None


def euros(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d} €"


def panels(draft: Draft, area_m2: Decimal) -> int:
    if draft.amount is None or draft.unit is None or area_m2 <= 0:
        raise ValueError("Incomplete quantity")
    if draft.unit == "area":
        return ceil(draft.amount / area_m2)
    if draft.amount != int(draft.amount):
        raise ValueError("Fractional pieces")
    return int(draft.amount)


def clarification(draft: Draft) -> str | None:
    if draft.product == "waterproof":
        return "Pour les plaques hydrofuges, grand format (HYD) ou compact (MINI) ?"
    if draft.product in (None, "conflict"):
        return "Quel modèle souhaitez-vous ? Standard (STD), grand format (HYD) ou compact (MINI) ?"
    if draft.amount is None:
        return "Quelle quantité souhaitez-vous, en plaques ou en m² ?"
    if draft.unit is None:
        return f"Vous souhaitez {draft.amount} plaques ou {draft.amount} m² ?"
    return None


def instructions(version: int) -> str:
    return (
        f"Pour commander, dites ou écrivez « Je valide le devis {version} ». "
        "Vous pouvez modifier la demande ou répondre « Annuler »."
    )


async def _confirm(
    db: AsyncSession, item: Inbox, quote: Quote | None, version: int | None
) -> Answer:
    if quote is None or quote.version != version or quote.state != "open":
        if quote and quote.version == version and quote.state == "confirmed":
            return Answer("Ce devis a déjà été validé. Aucune nouvelle commande enregistrée.")
        return Answer("Ce devis n’est pas actif. Vérifiez le numéro du dernier devis.")
    sent = await db.scalar(select(Outbox.state).where(Outbox.action_key == f"quote:{quote.id}"))
    if sent not in {"accepted", "delivered"}:
        return Answer("Attendez la réception du devis avant de le valider.")
    order_id = await reserve_quote(db, inbox_id=item.id, version=quote.version)
    if order_id is not None:
        return Answer("Votre commande est confirmée !", order_id=order_id)
    if quote.state == "unavailable":
        return Answer("Stock insuffisant. Ce devis est clos. Merci de modifier la quantité.")
    return Answer("Ce devis n’est plus valable. Demandez un nouveau devis au tarif actuel.")


async def respond(db: AsyncSession, item: Inbox, request: Request) -> Answer:
    if item.workflow != "orders":
        raise ValueError("Invalid workflow")
    if request.action == "unsupported":
        return Answer("Je n’ai pas pu transcrire ce message. Merci de le reformuler par écrit.")

    await db.execute(
        insert(Conversation)
        .values(business_id=item.business_id, sender_key=item.sender_key)
        .on_conflict_do_nothing()
    )
    thread = (
        await db.scalars(
            select(Conversation)
            .where(
                Conversation.business_id == item.business_id,
                Conversation.sender_key == item.sender_key,
            )
            .with_for_update()
        )
    ).one()
    last = await db.scalar(
        select(Quote)
        .where(Quote.conversation_id == thread.id, Quote.version == thread.last_version)
        .with_for_update()
    )
    active = last if last and last.state == "open" else None

    if request.action == "confirm":
        return await _confirm(db, item, last, request.version)
    if request.action == "cancel":
        if active is None and thread.draft is None:
            return Answer("Aucun devis en cours à annuler.")
        if active:
            active.state = "cancelled"
        thread.draft = None
        db.add(
            AuditEvent(
                correlation_id=item.id,
                actor_role="customer",
                action="cancel",
                outcome="cancelled",
                resource_id=thread.id,
                version=thread.last_version,
            )
        )
        return Answer("Demande annulée. Aucune réservation effectuée.")
    if request.action == "clarify":
        if active:
            return Answer(instructions(active.version))
        return Answer(
            clarification(Draft.model_validate(thread.draft or {}))
            or "Précisez le modèle et la quantité."
        )

    replacing = active is not None or (
        last is not None and last.state == "superseded" and thread.draft is not None
    )
    if active:
        active.state = "superseded"
        # Release the unique open-quote slot before inserting a replacement.
        await db.flush()
    prefix = f"Le devis {thread.last_version} est caduc. " if active else ""
    if request.action == "invalid":
        thread.draft = {}
        return Answer(prefix + "Indiquez une seule quantité positive en m² ou en plaques entières.")

    draft = Draft.model_validate(thread.draft or {})
    if request.fields:
        provided = request.fields.model_dump(exclude_none=True)
        draft = draft.model_copy(update=provided)
    thread.draft = draft.model_dump(mode="json", exclude_none=True)
    if prompt := clarification(draft):
        return Answer(prefix + prompt)

    product = await db.get(Product, draft.product)
    stock = await db.get(Inventory, draft.product)
    if product is None or stock is None:
        return Answer(prefix + "Cette référence est indisponible. Choisissez un autre modèle.")
    try:
        quantity = panels(draft, product.area_m2)
    except ValueError:
        thread.draft = draft.model_dump(mode="json", exclude_none=True, exclude={"amount"})
        return Answer(prefix + "Le nombre de plaques doit être entier. Précisez la quantité.")
    if quantity > stock.available:
        thread.draft = draft.model_dump(mode="json", exclude_none=True, exclude={"amount"})
        return Answer(
            prefix + f"Stock insuffisant pour {product.sku}. "
            f"Il reste {stock.available} plaque(s). Modifiez votre demande."
        )

    thread.last_version += 1
    thread.draft = None
    offer = Quote(
        conversation_id=thread.id,
        version=thread.last_version,
        sku=product.sku,
        quantity=quantity,
        unit_cents=product.price_cents,
    )
    db.add(offer)
    await db.flush()
    db.add(
        AuditEvent(
            correlation_id=item.id,
            actor_role="customer",
            action="quote",
            outcome="open",
            resource_id=offer.id,
            version=offer.version,
        )
    )
    replacement = f" • Remplace le devis {offer.version - 1}" if replacing else ""
    unit = "pièce" if quantity == 1 else "pièces"
    return Answer(
        f"Devis {offer.version}{replacement}. Plaque {product.name.lower()} ({product.sku}), "
        f"{quantity} {unit} à {euros(offer.unit_cents)} l’unité. "
        f"Total à payer {euros(offer.total_cents)}. {instructions(offer.version)}",
        quote_id=offer.id,
    )
