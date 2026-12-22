"""Offline tests for the concrete GoogleCloudStorageClient adapter."""

import hashlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import ValidationError

from predylics.config import Settings
from predylics.storage.gcs import GoogleCloudStorageClient
from predylics.storage.store import CloudObjectStorage, StorageError, build_storage

ROOT = Path(__file__).resolve().parents[2]


class _NotFoundError(Exception):
    code = 404


_NotFoundError.__name__ = "NotFound"


class _FakeBlob:
    def __init__(
        self,
        store: dict[tuple[str, str, int], bytes],
        bucket: str,
        key: str,
        generation: int | None = None,
    ) -> None:
        self._store = store
        self._bucket = bucket
        self._key = key
        self.generation = generation
        self.metadata: dict[str, str] | None = None
        self.last_upload_kwargs: dict[str, object] = {}
        self.made_public = False

    def make_public(self) -> None:
        self.made_public = True
        raise AssertionError("Medical PDFs must never be made public")

    def upload_from_string(self, data: bytes, **kwargs: object) -> None:
        self.last_upload_kwargs = dict(kwargs)
        assert kwargs.get("if_generation_match") == 0
        assert kwargs.get("content_type") == "application/pdf"
        self.generation = 1700000001
        self._store[(self._bucket, self._key, self.generation)] = data

    def download_as_bytes(self) -> bytes:
        assert self.generation is not None
        try:
            return self._store[(self._bucket, self._key, self.generation)]
        except KeyError:
            raise _NotFoundError("not found") from None

    def delete(self, *, if_generation_match: int | None = None) -> None:
        assert if_generation_match == self.generation
        assert self.generation is not None
        if (self._bucket, self._key, self.generation) not in self._store:
            raise _NotFoundError("not found")
        del self._store[(self._bucket, self._key, self.generation)]


class _FakeBucket:
    def __init__(self, store: dict[tuple[str, str, int], bytes], name: str) -> None:
        self._store = store
        self._name = name
        self.blobs: list[_FakeBlob] = []

    def blob(self, key: str, *, generation: int | None = None) -> _FakeBlob:
        b = _FakeBlob(self._store, self._name, key, generation=generation)
        self.blobs.append(b)
        return b


class _FakeGcsSdkClient:
    def __init__(self) -> None:
        self.store: dict[tuple[str, str, int], bytes] = {}
        self.buckets: dict[str, _FakeBucket] = {}

    def bucket(self, name: str) -> _FakeBucket:
        if name not in self.buckets:
            self.buckets[name] = _FakeBucket(self.store, name)
        return self.buckets[name]


def test_gcs_client_enforces_private_create_only_generation_pinned_operations() -> None:
    sdk = _FakeGcsSdkClient()
    gcs_client = GoogleCloudStorageClient(sdk_client=sdk)
    storage = CloudObjectStorage("predylics-private-medical", gcs_client)

    payload = b"%PDF-1.4\nSynthetic private prescription\n%%EOF\n"
    stored = storage.store(payload, namespace="prescriptions")
    assert stored.object_key.startswith("prescriptions/")
    assert stored.object_version == "1700000001"
    assert stored.digest == hashlib.sha256(payload).digest()

    # Upload used create-only generation match and recorded SHA-256 metadata, never public ACLs.
    uploaded_blob = sdk.buckets["predylics-private-medical"].blobs[0]
    assert uploaded_blob.metadata == {"sha256": stored.digest.hex()}
    assert uploaded_blob.made_public is False

    # Verified read returns exact bytes; tampering triggers digest_mismatch.
    assert (
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )
        == payload
    )
    sdk.store[("predylics-private-medical", stored.object_key, 1700000001)] = payload + b"x"
    with pytest.raises(StorageError, match="digest_mismatch"):
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )

    # Generation-pinned delete succeeds and subsequent read raises object_not_found.
    storage.delete(stored.object_key, stored.object_version, namespace="prescriptions")
    with pytest.raises(StorageError, match="object_not_found"):
        storage.read_verified(
            stored.object_key, stored.object_version, stored.digest, namespace="prescriptions"
        )
    # Deleting already-absent generation is idempotent.
    storage.delete(stored.object_key, stored.object_version, namespace="prescriptions")


def test_build_storage_wires_gcs_sdk_and_fails_closed_when_sdk_missing(
    messaging: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    gcs_settings = messaging.model_copy(
        update={
            "medical_storage_backend": "gcs",
            "medical_storage_bucket": "predylics-private-medical",
        }
    )

    # When google-cloud-storage is unavailable, fail closed with clear reason code.
    monkeypatch.setitem(sys.modules, "google.cloud.storage", None)  # type: ignore[arg-type]
    with pytest.raises(StorageError, match="gcs_sdk_unavailable"):
        build_storage(gcs_settings)

    # When google.cloud.storage is present, build_storage wires GoogleCloudStorageClient.
    fake_sdk = _FakeGcsSdkClient()
    fake_storage_mod = SimpleNamespace(Client=lambda: fake_sdk)
    fake_cloud_mod = ModuleType("google.cloud")
    fake_cloud_mod.storage = fake_storage_mod  # type: ignore[attr-defined]
    fake_google_mod = ModuleType("google")
    fake_google_mod.cloud = fake_cloud_mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", fake_google_mod)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud_mod)
    monkeypatch.setitem(sys.modules, "google.cloud.storage", fake_storage_mod)  # type: ignore[arg-type]

    built = build_storage(gcs_settings)
    assert isinstance(built, CloudObjectStorage)
    stored = built.store(b"%PDF-1.4\nok\n%%EOF\n", namespace="reports")
    assert stored.object_version == "1700000001"


def test_missing_gcs_credentials_and_missing_bucket_fail_closed_without_fallback(
    messaging: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Missing bucket name is rejected at configuration validation time.
    with pytest.raises(ValidationError, match="medical_storage_bucket"):
        Settings(
            **{
                **messaging.model_dump(),
                "medical_storage_backend": "gcs",
                "medical_storage_bucket": "",
            }
        )

    # Missing ADC credentials must raise StorageError and never fall back to local/anonymous store.
    class _DefaultCredentialsError(Exception):
        pass

    def _raise_missing_creds() -> None:
        raise _DefaultCredentialsError("Could not automatically determine credentials")

    fake_storage_mod = SimpleNamespace(Client=_raise_missing_creds)
    fake_cloud_mod = ModuleType("google.cloud")
    fake_cloud_mod.storage = fake_storage_mod  # type: ignore[attr-defined]
    fake_google_mod = ModuleType("google")
    fake_google_mod.cloud = fake_cloud_mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", fake_google_mod)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud_mod)
    monkeypatch.setitem(sys.modules, "google.cloud.storage", fake_storage_mod)  # type: ignore[arg-type]

    gcs_settings = messaging.model_copy(
        update={
            "medical_storage_backend": "gcs",
            "medical_storage_bucket": "predylics-private-medical",
        }
    )
    with pytest.raises(StorageError, match="gcs_credentials_unavailable"):
        build_storage(gcs_settings)


def test_dockerfile_and_terraform_align_on_gcs_packaging_and_private_bucket_config() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert ".[gcs]" in dockerfile

    tf_main = (ROOT / "infra" / "main.tf").read_text(encoding="utf-8")
    assert 'name  = "MEDICAL_STORAGE_BACKEND"' in tf_main
    assert 'value = "gcs"' in tf_main
    assert 'name  = "MEDICAL_STORAGE_BUCKET"' in tf_main
    assert "uniform_bucket_level_access = true" in tf_main
    assert 'public_access_prevention    = "enforced"' in tf_main
    assert "service_account = google_service_account.runtime.email" in tf_main
