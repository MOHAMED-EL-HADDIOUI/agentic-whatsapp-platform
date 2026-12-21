"""Private medical document validation and storage. Zero public links, zero AI."""

from predylics.storage.pdf import (
    PdfValidationError,
    ValidatedPdf,
    extract_patient_identifiers,
    validate_filename,
    validate_pdf,
)
from predylics.storage.store import (
    CloudObjectClient,
    CloudObjectStorage,
    DocumentStorage,
    LocalPrivateStorage,
    StorageError,
    StoredObject,
    build_storage,
)

__all__ = [
    "CloudObjectClient",
    "CloudObjectStorage",
    "DocumentStorage",
    "LocalPrivateStorage",
    "PdfValidationError",
    "StorageError",
    "StoredObject",
    "ValidatedPdf",
    "build_storage",
    "extract_patient_identifiers",
    "validate_filename",
    "validate_pdf",
]
