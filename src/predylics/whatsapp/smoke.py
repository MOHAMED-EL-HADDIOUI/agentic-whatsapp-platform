"""Explicitly opt-in WhatsApp Cloud API live connectivity smoke test.

Never runs automatically. Requires WHATSAPP_LIVE_TESTS=true and --send to transmit one
harmless synthetic text message to WHATSAPP_TEST_RECIPIENT. Never touches orders,
inventory, patient records, or PDF documents.
"""

import argparse
import asyncio
import json
import sys

from predylics.config import Settings
from predylics.prescriptions.identity import IdentityError, normalize_e164, whatsapp_sender_id
from predylics.whatsapp.client import WhatsAppCloudClient, WhatsAppError

SMOKE_MESSAGE = (
    "Predylics WhatsApp Cloud API connectivity smoke test "
    "(synthetic message; no order or medical action)."
)


async def run_smoke(*, send: bool = False) -> tuple[int, dict[str, object]]:
    settings = Settings()
    try:
        settings.require_cloud_api()
    except ValueError as exc:
        return 2, {"status": "incomplete_config", "detail": str(exc)}

    phone_id = settings.effective_orders_phone_id
    recipient_raw = settings.whatsapp_test_recipient
    if not recipient_raw:
        return 2, {
            "status": "incomplete_config",
            "detail": "Set WHATSAPP_TEST_RECIPIENT to an E.164 test phone number",
        }
    try:
        recipient_e164 = normalize_e164(recipient_raw)
        recipient_digits = whatsapp_sender_id(recipient_e164)
    except IdentityError:
        return 2, {
            "status": "invalid_recipient",
            "detail": "WHATSAPP_TEST_RECIPIENT must be a valid E.164 number",
        }

    if not send:
        return 0, {
            "status": "dry_run_ok",
            "api_version": settings.whatsapp_api_version,
            "phone_number_id": phone_id,
            "live_tests_enabled": settings.whatsapp_live_tests,
            "webhook_base_url_configured": bool(settings.whatsapp_webhook_base_url),
        }

    if not settings.whatsapp_live_tests:
        return 2, {
            "status": "opt_in_required",
            "detail": "Set WHATSAPP_LIVE_TESTS=true to permit a live smoke-test send",
        }

    client = WhatsAppCloudClient.from_settings(settings)
    try:
        provider_id = await client.send_text(
            phone_id, recipient_whatsapp_id=recipient_digits, text=SMOKE_MESSAGE
        )
    except WhatsAppError as exc:
        return 1, {
            "status": "failed",
            "reason_code": exc.reason_code,
            "http_status": exc.status_code,
        }
    return 0, {
        "status": "accepted",
        "api_version": settings.whatsapp_api_version,
        "phone_number_id": phone_id,
        "provider_message_id": provider_id,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send",
        action="store_true",
        help="Send one harmless synthetic text message (requires WHATSAPP_LIVE_TESTS=true)",
    )
    args = parser.parse_args()
    code, payload = asyncio.run(run_smoke(send=args.send))
    print(json.dumps(payload, indent=2))
    sys.exit(code)


if __name__ == "__main__":
    main()
