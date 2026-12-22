"""Concrete private Google Cloud Storage client implementing CloudObjectClient.

Uses Application Default Credentials (Cloud Run runtime service account via Workload Identity /
attached SA). Never sets public ACLs, never generates public/signed URLs, and pins object
generations to prevent silent overwrites or stale reads.
"""

from typing import Protocol

from predylics.storage.errors import StorageError


class _GcsBlob(Protocol):
    generation: int | str | None
    metadata: dict[str, str] | None

    def upload_from_string(
        self,
        data: bytes,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None: ...

    def download_as_bytes(self) -> bytes: ...

    def delete(self, *, if_generation_match: int) -> None: ...


class _GcsBucket(Protocol):
    def blob(self, blob_name: str, *, generation: int | None = None) -> _GcsBlob: ...


class _GcsSdkClient(Protocol):
    def bucket(self, bucket_name: str) -> _GcsBucket: ...


class GoogleCloudStorageClient:
    """Private GCS adapter backed by google-cloud-storage (lazy-imported)."""

    def __init__(self, sdk_client: _GcsSdkClient | None = None) -> None:
        if sdk_client is not None:
            self._sdk = sdk_client
            return
        try:
            from google.cloud import storage as gcs_storage
        except ImportError as exc:
            raise StorageError("gcs_sdk_unavailable") from exc
        try:
            self._sdk = gcs_storage.Client()
        except Exception as exc:
            raise StorageError("gcs_credentials_unavailable") from exc

    def put_private_object(self, bucket: str, key: str, data: bytes, *, sha256_hex: str) -> str:
        bucket_ref = self._sdk.bucket(bucket)
        blob = bucket_ref.blob(key)
        blob.metadata = {"sha256": sha256_hex}
        # if_generation_match=0 enforces atomic create-only writes (never overwrite existing key).
        blob.upload_from_string(
            data,
            content_type="application/pdf",
            if_generation_match=0,
        )
        generation = getattr(blob, "generation", None)
        if generation is None:
            raise StorageError("missing_object_version")
        return str(generation)

    def get_private_object(self, bucket: str, key: str, version: str) -> bytes:
        try:
            generation = int(version)
        except ValueError as exc:
            raise StorageError("invalid_object_version") from exc
        bucket_ref = self._sdk.bucket(bucket)
        blob = bucket_ref.blob(key, generation=generation)
        try:
            raw: bytes = blob.download_as_bytes()
        except Exception as exc:
            if type(exc).__name__ == "NotFound" or getattr(exc, "code", None) == 404:
                raise FileNotFoundError(key) from None
            raise
        return raw

    def delete_private_object(self, bucket: str, key: str, version: str) -> None:
        try:
            generation = int(version)
        except ValueError as exc:
            raise StorageError("invalid_object_version") from exc
        bucket_ref = self._sdk.bucket(bucket)
        blob = bucket_ref.blob(key, generation=generation)
        try:
            blob.delete(if_generation_match=generation)
        except Exception as exc:
            if type(exc).__name__ == "NotFound" or getattr(exc, "code", None) == 404:
                return
            raise
