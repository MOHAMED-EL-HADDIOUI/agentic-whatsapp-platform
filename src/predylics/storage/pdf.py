"""Deterministic PDF structural validation, SHA-256 fingerprinting and clinical ID extraction.

Never logs PDF bytes or extracted text. Never invokes AI or external services.
"""

import hashlib
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

_PDF_HEADER_RE = re.compile(rb"^%PDF-[12]\.[0-7]\r?\n")
_UNSAFE_PDF_TOKENS = (
    b"/JavaScript",
    b"/JS",
    b"/Launch",
    b"/OpenAction",
    b"/AA",
    b"/EmbeddedFile",
    b"/RichMedia",
    b"/XFA",
)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,127}$")
_MAX_EXTRACTED_TEXT_CHARS = 262_144

_PATIENT_ID_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\bidentifiant\s+patient(?:\s+fictif)?\s*[:/\-]\s*([A-Za-z0-9][A-Za-z0-9_-]{1,63})\b"
    ),
    re.compile(
        r"(?i)\bpatient(?:\s+id|\s+code|\s+ref|\s+identifier)\s*[:/\-]\s*"
        r"([A-Za-z0-9][A-Za-z0-9_-]{1,63})\b"
    ),
    re.compile(
        r"(?i)\b(?:bilan|ordonnance)\s+ficti(?:f|ve)\s*[•·:\-]\s*"
        r"([A-Za-z0-9][A-Za-z0-9_-]{1,63})\b"
    ),
)


class PdfValidationError(ValueError):
    """Structured rejection reason safe for audit logs (contains no document content)."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


@dataclass(frozen=True, slots=True)
class ValidatedPdf:
    digest: bytes
    sha256_hex: str
    byte_size: int
    page_count: int
    patient_identifiers: frozenset[str]

    def single_patient_id(self) -> str:
        """Return the single unambiguous clinical patient identifier or raise."""
        if not self.patient_identifiers:
            raise PdfValidationError("missing_patient_identifier")
        if len(self.patient_identifiers) > 1:
            raise PdfValidationError("ambiguous_patient_identifier")
        return next(iter(self.patient_identifiers))


def validate_filename(filename: str) -> str:
    """Reject path traversal, separators, drive letters, null bytes and unsafe filenames."""
    if not filename or "\x00" in filename:
        raise PdfValidationError("unsafe_filename")
    if "/" in filename or "\\" in filename or ".." in filename or ":" in filename:
        raise PdfValidationError("unsafe_filename")
    stripped = filename.strip()
    if stripped != filename or not _SAFE_FILENAME_RE.fullmatch(filename):
        raise PdfValidationError("unsafe_filename")
    return filename


def extract_patient_identifiers(text: str) -> frozenset[str]:
    """Deterministically extract normalized clinical patient identifiers from PDF text."""
    found: set[str] = set()
    for pattern in _PATIENT_ID_PATTERNS:
        for match in pattern.finditer(text):
            found.add(match.group(1).strip().upper())
    return frozenset(found)


def _has_unsafe_active_content(raw: bytes, reader: PdfReader) -> bool:
    for token in _UNSAFE_PDF_TOKENS:
        if re.search(re.escape(token) + rb"(?![A-Za-z0-9])", raw):
            return True
    try:
        root = reader.trailer.get("/Root")
        if root is not None:
            catalog = root.get_object()
            for key in ("/OpenAction", "/AA", "/Names", "/AcroForm"):
                if key in catalog:
                    if key in ("/OpenAction", "/AA"):
                        return True
                    entry = catalog[key].get_object()
                    if isinstance(entry, dict) and (
                        "/JavaScript" in entry or "/EmbeddedFiles" in entry or "/XFA" in entry
                    ):
                        return True
    except Exception:
        return True
    return False


def validate_pdf(
    data: bytes,
    *,
    max_bytes: int,
    max_pages: int = 20,
    filename: str | None = None,
) -> ValidatedPdf:
    """Validate PDF signature, size, encryption, structure and extract clinical patient IDs."""
    if filename is not None:
        validate_filename(filename)
    if not data:
        raise PdfValidationError("empty_file")
    if len(data) > max_bytes:
        raise PdfValidationError("file_too_large")
    if not _PDF_HEADER_RE.match(data[:16]):
        raise PdfValidationError("invalid_pdf_signature")
    tail = data[-1024:]
    if b"%%EOF" not in tail:
        raise PdfValidationError("missing_pdf_eof")

    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
    except (PdfReadError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise PdfValidationError("malformed_pdf") from None
    except Exception:
        raise PdfValidationError("malformed_pdf") from None

    if reader.is_encrypted:
        raise PdfValidationError("encrypted_pdf")

    try:
        page_count = len(reader.pages)
    except Exception:
        raise PdfValidationError("malformed_pdf") from None

    if page_count < 1:
        raise PdfValidationError("malformed_pdf")
    if page_count > max_pages:
        raise PdfValidationError("too_many_pages")

    if _has_unsafe_active_content(data, reader):
        raise PdfValidationError("unsafe_active_content")

    chunks: list[str] = []
    total_chars = 0
    try:
        for page in reader.pages:
            page_text = page.extract_text() or ""
            total_chars += len(page_text)
            if total_chars > _MAX_EXTRACTED_TEXT_CHARS:
                raise PdfValidationError("text_limit_exceeded")
            chunks.append(page_text)
    except PdfValidationError:
        raise
    except Exception:
        raise PdfValidationError("malformed_pdf") from None

    digest = hashlib.sha256(data).digest()
    identifiers = extract_patient_identifiers("\n".join(chunks))
    return ValidatedPdf(
        digest=digest,
        sha256_hex=digest.hex(),
        byte_size=len(data),
        page_count=page_count,
        patient_identifiers=identifiers,
    )
