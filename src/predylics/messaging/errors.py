"""Shared messaging transport error types with zero domain-handler dependencies."""


class NotSent(Exception):
    """The transport guarantees the request never left this process."""
