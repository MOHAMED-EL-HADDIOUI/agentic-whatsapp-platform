"""Delivery status resolution distinguishing accepted, sent, delivered, read, failed, unknown."""

from typing import Literal

type DeliveryLifecycleState = Literal[
    "pending", "dispatching", "accepted", "sent", "delivered", "read", "failed", "unknown"
]


def resolve_message_status(outbox_state: str, receipts: set[str]) -> DeliveryLifecycleState:
    """Resolve observable status without conflating API acceptance with recipient delivery."""
    if outbox_state == "unknown":
        if "read" in receipts:
            return "read"
        if "delivered" in receipts:
            return "delivered"
        if "failed" in receipts:
            return "failed"
        return "unknown"
    if "read" in receipts:
        return "read"
    if "delivered" in receipts or outbox_state == "delivered":
        return "delivered"
    if "failed" in receipts or outbox_state == "failed":
        return "failed"
    if "sent" in receipts:
        return "sent"
    if outbox_state in ("pending", "dispatching", "accepted"):
        return outbox_state  # type: ignore[return-value]
    return "unknown"
