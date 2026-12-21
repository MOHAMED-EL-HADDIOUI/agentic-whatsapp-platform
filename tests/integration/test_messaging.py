import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from predylics.messaging.models import Inbox, Outbox


@pytest.mark.asyncio
async def test_transport_and_business_deduplication(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    def message(business: str) -> Inbox:
        return Inbox(
            business_id=business,
            sender_key="customer",
            provider_message_id="same-event",
            workflow="orders",
        )

    async with sessions.begin() as db:
        first, second = message("one"), message("two")
        db.add_all([first, second])
        await db.flush()
        db.add(Outbox(inbox_id=first.id, action_key="confirmation-1"))
    with pytest.raises(IntegrityError, match="uq_inbox_business_id_provider_message_id"):
        async with sessions.begin() as db:
            db.add(message("one"))
    with pytest.raises(IntegrityError, match="uq_outbox_action_key"):
        async with sessions.begin() as db:
            db.add(Outbox(inbox_id=second.id, action_key="confirmation-1"))
