"""Signed WhatsApp notifications through the real worker with offline voice and delivery."""

import hmac
import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from main import create_app
from predylics.ai.provider import Extraction, OrderProvider, Result
from predylics.config import Settings
from predylics.messaging.dispatch import dispatch_one
from predylics.messaging.envelopes import Reply
from predylics.messaging.models import Inbox, Outbox
from predylics.messaging.processing import Sessions, process_one
from predylics.orders.models import Conversation, Inventory, Order, Product, Quote, Reservation
from predylics.orders.seed import seed_catalogue
from predylics.worker import build_handlers

pytestmark = pytest.mark.asyncio


class Chat:
    def __init__(self, sessions: Sessions, config: Settings, client: AsyncClient) -> None:
        self.sessions = sessions
        self.config = config
        self.client = client
        self.sent: list[Reply] = []
        self.provider: OrderProvider | None = None

    async def send(self, business: str, reply: Reply) -> str:
        assert business == "100"
        self.sent.append(reply)
        return f"fake-{uuid4()}"

    async def transcribe(self, media: str) -> str | None:
        return {
            "voice1": "Il me faut sept mètres carrés de plaques standard.",
            "voice2": "Je valide le devis deux.",
            "voice3": "Finalement cinq plaques imperméables de grande taille.",
        }.get(media)

    async def request(
        self,
        value: str,
        *,
        voice: bool = False,
        sender: str = "101",
        dispatch: bool = True,
        message_id: str | None = None,
    ) -> str:
        message = {
            "id": message_id or str(uuid4()),
            "from": sender,
            "type": "audio" if voice else "text",
            **({"audio": {"id": value}} if voice else {"text": {"body": value}}),
        }
        body = json.dumps(
            {
                "object": "whatsapp_business_account",
                "entry": [
                    {
                        "changes": [
                            {
                                "field": "messages",
                                "value": {
                                    "metadata": {"phone_number_id": "100"},
                                    "messages": [message],
                                },
                            }
                        ]
                    }
                ],
            }
        ).encode()
        signature = hmac.digest(b"test-signature-secret", body, "sha256").hex()
        response = await self.client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={"X-Hub-Signature-256": "sha256=" + signature},
        )
        assert response.status_code == 200
        worked = await process_one(
            self.sessions,
            self.config,
            build_handlers(self.config, provider=self.provider, speech=self.transcribe),
        )
        if not dispatch or not worked:
            return ""
        before = len(self.sent)
        assert await dispatch_one(self.sessions, self.config, self)
        assert len(self.sent) == before + 1
        assert self.sent[-1].recipient == sender
        return self.sent[-1].text


@pytest_asyncio.fixture
async def chat(sessions: Sessions, messaging: Settings) -> AsyncIterator[Chat]:
    async with sessions.begin() as db:
        await seed_catalogue(db)
    app = create_app(messaging)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        app.state.sessions = sessions
        yield Chat(sessions, messaging, client)


async def test_reference_journey_and_duplicate_confirmations(chat: Chat) -> None:
    first = await chat.request("voice1", voice=True)
    assert all(part in first for part in ("Devis 1", "STD", "3 pièces", "9,20 €", "27,60 €"))
    second = await chat.request("Non, finalement cinq plaques hydrofuges grand format")
    assert all(
        part in second
        for part in (
            "Devis 2",
            "Remplace le devis 1",
            "HYD",
            "5 pièces",
            "14,80 €",
            "74,00 €",
            "Je valide le devis 2",
            "Annuler",
        )
    )
    assert "pas actif" in await chat.request("Je valide le devis 1")
    assert "Pour commander" in await chat.request("Oui")
    assert "Pour commander" in await chat.request("Je ne valide pas le devis 2")
    assert "pas actif" in await chat.request("Je valide le devis 2", sender="202")
    async with chat.sessions() as db:
        assert (await db.get_one(Inventory, "HYD")).available == 12
        assert await db.scalar(select(Order.id)) is None
    confirmed = await chat.request("voice2", voice=True, message_id="confirm")
    assert confirmed == "Votre commande est confirmée !"
    assert not await chat.request("voice2", voice=True, message_id="confirm")
    assert "déjà" in await chat.request("Je valide le devis 2")
    async with chat.sessions() as db:
        assert (await db.get_one(Inventory, "STD")).available == 40
        assert (await db.get_one(Inventory, "HYD")).available == 7
        assert (await db.scalars(select(Quote.state).order_by(Quote.version))).all() == [
            "superseded",
            "confirmed",
        ]
        for model in (Reservation, Order):
            assert await db.scalar(select(func.count()).select_from(model)) == 1
        assert (
            await db.scalar(
                select(func.count())
                .select_from(Outbox)
                .where(Outbox.action_key.like("order-confirmed:%"))
            )
            == 1
        )
        assert all(not x.encrypted_payload for x in await db.scalars(select(Inbox)))


async def test_clarifications_and_cancellation(chat: Chat) -> None:
    assert "Devis 1" in await chat.request("3 plaques STD")
    assert "grand format" in await chat.request("4,5 m² de plaques hydrofuges")
    assert "pas actif" in await chat.request("Je valide le devis 1")
    answer = await chat.request("compact")
    assert "Devis 2" in answer and "3 pièces" in answer and "26,70 €" in answer
    assert "annulée" in await chat.request("Annuler")
    assert "pas actif" in await chat.request("Je valide le devis deux")
    assert "plaques ou" in await chat.request("7 STD")
    assert "27,60 €" in await chat.request("m²")
    async with chat.sessions() as db:
        assert await db.scalar(select(Conversation.draft)) is None
        assert await db.scalar(select(Reservation.id)) is None


async def test_missing_stock_and_changed_price(chat: Chat) -> None:
    assert "Stock insuffisant" in await chat.request("13 plaques HYD")
    assert "Devis 1" in await chat.request("5 plaques")
    async with chat.sessions.begin() as db:
        await db.execute(update(Inventory).where(Inventory.sku == "HYD").values(available=1))
    assert "Stock insuffisant" in await chat.request("Je valide le devis 1")
    assert "Devis 2" in await chat.request("1 plaque STD")
    async with chat.sessions.begin() as db:
        await db.execute(update(Product).where(Product.sku == "STD").values(price_cents=999))
    assert "tarif actuel" in await chat.request("Je valide le devis 2")
    async with chat.sessions() as db:
        assert await db.scalar(select(Order.id)) is None


async def test_superseded_queued_quote_is_never_sent(chat: Chat) -> None:
    await chat.request("7 m2 STD", dispatch=False)
    await chat.request("5 plaques HYD", dispatch=False)
    assert await dispatch_one(chat.sessions, chat.config, chat)
    assert not chat.sent
    assert await dispatch_one(chat.sessions, chat.config, chat)
    assert len(chat.sent) == 1 and "Devis 2" in chat.sent[0].text


async def test_missing_transcript_and_unseen_quote(chat: Chat) -> None:
    assert "par écrit" in await chat.request("Je valide le devis 1", voice=True)
    await chat.request("1 plaque STD", dispatch=False)
    await chat.request("Je valide le devis 1", dispatch=False)
    async with chat.sessions() as db:
        assert await db.scalar(select(Order.id)) is None
    for _ in range(2):
        assert await dispatch_one(chat.sessions, chat.config, chat)
    assert "Attendez" in chat.sent[-1].text


async def test_assisted_voice_edit_requires_explicit_local_confirmation(chat: Chat) -> None:
    provider = AsyncMock(spec=OrderProvider)
    provider.extract.return_value = Result(
        200, 1, "mock", {}, Extraction(product="HYD", quantity=5)
    )
    chat.provider = provider
    assert "27,60 €" in await chat.request("7 m² STD")
    replacement = await chat.request("voice3", voice=True)
    assert "Remplace le devis 1" in replacement and "74,00 €" in replacement
    assert "pas actif" in await chat.request("Je valide le devis 1")
    async with chat.sessions() as db:
        assert (await db.get_one(Inventory, "HYD")).available == 12
    assert "confirmée" in await chat.request("voice2", voice=True)
    provider.extract.assert_awaited_once_with("5 plaques impermeable de grande taille")
    async with chat.sessions() as db:
        assert (await db.get_one(Inventory, "HYD")).available == 7
        assert await db.scalar(select(func.count()).select_from(Order)) == 1


async def test_model_failure_invalidates_old_offer_and_preserves_quantity(chat: Chat) -> None:
    provider = AsyncMock(spec=OrderProvider)
    provider.extract.side_effect = TimeoutError
    chat.provider = provider
    await chat.request("3 plaques STD")
    answer = await chat.request("5 plaques imperméables de grande taille")
    assert "caduc" in answer and "modèle" in answer
    assert "pas actif" in await chat.request("Je valide le devis 1")
    assert "74,00 €" in await chat.request("HYD")
    provider.extract.assert_awaited_once()
    async with chat.sessions() as db:
        assert await db.scalar(select(Order.id)) is None
