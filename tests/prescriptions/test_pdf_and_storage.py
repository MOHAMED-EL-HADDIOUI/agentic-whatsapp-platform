import hashlib
import io
from pathlib import Path

import pytest
from pypdf import PdfWriter

from predylics.prescriptions.handler import LocalMediaFetcher, MediaFetchError
from predylics.storage.pdf import PdfValidationError, validate_filename, validate_pdf
from predylics.storage.store import CloudObjectStorage, LocalPrivateStorage, StorageError

ROOT = Path(__file__).resolve().parents[2]

EXPECTED_FIXTURES = {
    "bilan-P01.pdf": (
        "P01",
        "b5b98f31b4cb1fa490f8d14857a47d59488e6208dbf71fb008555acfeef03def",
    ),
    "ordonnance-P01.pdf": (
        "P01",
        "3c92063c67e639125d4aec95f46cac02a2a81180f96dc874c8da901b2d9f48e2",
    ),
    "bilan-P02.pdf": (
        "P02",
        "530e0710c5c2e099ef0910b388002218ef75f902cd048a6cd33ef80cbd648ddc",
    ),
    "ordonnance-P02.pdf": (
        "P02",
        "11f4eb628b262afb59de1356ea1a36392d8f12fca70b53855f6f12228cba1769",
    ),
}


def make_pdf_bytes(*, text: str = "", encrypted: bool = False, js: bool = False) -> bytes:
    """Create a minimal valid PDF in memory for negative/edge validation tests."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    if text:
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 10 100 Td ({safe}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if js:
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject

        writer.root_object[NameObject("/OpenAction")] = DictionaryObject(
            {
                NameObject("/S"): NameObject("/JavaScript"),
                NameObject("/JS"): TextStringObject("app.alert('xss');"),
            }
        )
    if encrypted:
        writer.encrypt("secret-password")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.parametrize(("filename", "expected"), EXPECTED_FIXTURES.items())
def test_validates_all_four_supplied_pdf_fixtures_and_fingerprints(
    filename: str, expected: tuple[str, str]
) -> None:
    expected_patient, expected_sha = expected
    raw = (ROOT / filename).read_bytes()
    result = validate_pdf(raw, max_bytes=5_242_880, filename=filename)
    assert result.sha256_hex == expected_sha
    assert result.digest == bytes.fromhex(expected_sha)
    assert result.byte_size == len(raw)
    assert result.page_count == 1
    assert result.single_patient_id() == expected_patient


def test_rejects_empty_oversized_wrong_signature_and_malformed_pdfs() -> None:
    with pytest.raises(PdfValidationError, match="empty_file"):
        validate_pdf(b"", max_bytes=1024)

    p01 = (ROOT / "bilan-P01.pdf").read_bytes()
    with pytest.raises(PdfValidationError, match="file_too_large"):
        validate_pdf(p01, max_bytes=100)

    with pytest.raises(PdfValidationError, match="invalid_pdf_signature"):
        validate_pdf(b"not a pdf at all %%EOF", max_bytes=1024, filename="fake.pdf")

    with pytest.raises(PdfValidationError, match="missing_pdf_eof"):
        validate_pdf(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", max_bytes=1024)

    with pytest.raises(PdfValidationError, match="malformed_pdf"):
        validate_pdf(b"%PDF-1.4\ngarbage-body\n%%EOF\n", max_bytes=1024)


def test_rejects_encrypted_and_javascript_pdfs() -> None:
    encrypted = make_pdf_bytes(text="Identifiant patient fictif / P01", encrypted=True)
    with pytest.raises(PdfValidationError, match="encrypted_pdf"):
        validate_pdf(encrypted, max_bytes=1024 * 1024)

    active = make_pdf_bytes(text="Identifiant patient fictif / P01", js=True)
    with pytest.raises(PdfValidationError, match="unsafe_active_content"):
        validate_pdf(active, max_bytes=1024 * 1024)


def test_rejects_missing_and_ambiguous_patient_identifiers() -> None:
    blank = make_pdf_bytes(text="Document without clinical id")
    validated_blank = validate_pdf(blank, max_bytes=1024 * 1024)
    with pytest.raises(PdfValidationError, match="missing_patient_identifier"):
        validated_blank.single_patient_id()

    conflicting = make_pdf_bytes(
        text="Identifiant patient fictif / P01 and Identifiant patient fictif / P02"
    )
    validated_conflict = validate_pdf(conflicting, max_bytes=1024 * 1024)
    with pytest.raises(PdfValidationError, match="ambiguous_patient_identifier"):
        validated_conflict.single_patient_id()


@pytest.mark.parametrize(
    "bad_name",
    [
        "",
        "../ordonnance-P01.pdf",
        "..\\ordonnance-P01.pdf",
        "dir/ordonnance-P01.pdf",
        "dir\\ordonnance-P01.pdf",
        "C:ordonnance.pdf",
        "ordonnance\x00.pdf",
        ".hidden.pdf",
        " leading.pdf",
    ],
)
def test_rejects_unsafe_filenames_and_path_traversal_attempts(bad_name: str) -> None:
    with pytest.raises(PdfValidationError, match="unsafe_filename"):
        validate_filename(bad_name)


def test_private_local_storage_uses_opaque_keys_and_verifies_sha256(tmp_path: Path) -> None:
    storage = LocalPrivateStorage(tmp_path / "private_medical")
    raw = (ROOT / "ordonnance-P01.pdf").read_bytes()
    stored = storage.store(raw, namespace="prescriptions")

    assert "P01" not in stored.object_key
    assert "ordonnance" not in stored.object_key
    assert stored.digest == hashlib.sha256(raw).digest()
    assert stored.byte_size == len(raw)

    # Verified read returns exact bytes.
    assert (
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )
        == raw
    )

    # Path traversal keys are rejected.
    with pytest.raises(StorageError, match="invalid_object_key"):
        storage.read_verified(
            "../escape", stored.object_version, stored.digest, namespace="reports"
        )

    # On-disk tampering is caught by SHA-256 verification.
    stored_file = (
        tmp_path
        / "private_medical"
        / "prescriptions"
        / stored.object_key
        / f"{stored.object_version}.bin"
    )
    stored_file.write_bytes(raw + b"tampered")
    with pytest.raises(StorageError, match="digest_mismatch"):
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )


def test_cloud_storage_adapter_verifies_integrity_and_namespace_isolation() -> None:
    class InMemoryCloudClient:
        def __init__(self) -> None:
            self.objects: dict[tuple[str, str, str], bytes] = {}
            self.counter = 0

        def put_private_object(self, bucket: str, key: str, data: bytes, *, sha256_hex: str) -> str:
            self.counter += 1
            ver = f"gen{self.counter}"
            self.objects[(bucket, key, ver)] = data
            return ver

        def get_private_object(self, bucket: str, key: str, version: str) -> bytes:
            try:
                return self.objects[(bucket, key, version)]
            except KeyError:
                raise FileNotFoundError(key) from None

        def delete_private_object(self, bucket: str, key: str, version: str) -> None:
            self.objects.pop((bucket, key, version), None)

    client = InMemoryCloudClient()
    storage = CloudObjectStorage("private-medical-bucket", client)
    raw = (ROOT / "ordonnance-P02.pdf").read_bytes()
    stored = storage.store(raw, namespace="prescriptions")
    assert stored.object_key.startswith("prescriptions/")
    assert (
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )
        == raw
    )
    with pytest.raises(StorageError, match="invalid_object_key"):
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="reports"
        )


@pytest.mark.asyncio
async def test_local_media_fetcher_rejects_traversal_and_oversized_files(tmp_path: Path) -> None:
    sample = tmp_path / "m1.pdf"
    sample.write_bytes(b"x" * 200)
    fetcher = LocalMediaFetcher(tmp_path, max_bytes=100)
    with pytest.raises(MediaFetchError, match="unsafe_media_id"):
        await fetcher.fetch_pdf("200", "../secret")
    with pytest.raises(MediaFetchError, match="file_too_large"):
        await fetcher.fetch_pdf("200", "m1")
    with pytest.raises(MediaFetchError, match="media_not_found"):
        await fetcher.fetch_pdf("200", "missing")
