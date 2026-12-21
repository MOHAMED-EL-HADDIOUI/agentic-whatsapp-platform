"""Explicitly opt-in live WhatsApp Cloud API connectivity smoke test.

Skipped unless WHATSAPP_LIVE_TESTS=true, WHATSAPP_ACCESS_TOKEN, and WHATSAPP_TEST_RECIPIENT
are set. Sends one harmless synthetic text message only; never sends PDFs or reserves stock.
"""

import os

import pytest

from predylics.whatsapp.smoke import run_smoke

_LIVE_READY = (
    os.environ.get("WHATSAPP_LIVE_TESTS", "").strip().lower() == "true"
    and bool(os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip())
    and bool(os.environ.get("WHATSAPP_TEST_RECIPIENT", "").strip())
)


@pytest.mark.asyncio
@pytest.mark.skipif(
    not _LIVE_READY,
    reason="Opt-in live WhatsApp test skipped (set WHATSAPP_LIVE_TESTS=true and test credentials)",
)
async def test_live_whatsapp_synthetic_text_smoke() -> None:
    code, payload = await run_smoke(send=True)
    assert code == 0, payload
    assert payload["status"] == "accepted"
    assert isinstance(payload.get("provider_message_id"), str)
