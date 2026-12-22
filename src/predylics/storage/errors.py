"""Storage domain error definitions shared across local and cloud object adapters."""


class StorageError(RuntimeError):
    """Opaque storage failure safe for audit logs."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code
