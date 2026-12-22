"""Private, opaque-key medical document storage with integrity verification.

Never exposes public URLs, never uses patient identifiers in paths, never overwrites versions.
"""

import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

from predylics.config import Settings

type StorageNamespace = Literal["prescriptions", "reports"]

_VALID_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_VALID_NAMESPACES: frozenset[str] = frozenset({"prescriptions", "reports"})


class StorageError(RuntimeError):
    """Opaque storage failure safe for audit logs."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


@dataclass(frozen=True, slots=True)
class StoredObject:
    object_key: str
    object_version: str
    digest: bytes
    byte_size: int


class DocumentStorage(Protocol):
    def store(self, data: bytes, *, namespace: StorageNamespace) -> StoredObject: ...

    def read_verified(
        self,
        object_key: str,
        object_version: str,
        expected_digest: bytes,
        *,
        namespace: StorageNamespace,
    ) -> bytes: ...

    def delete(
        self, object_key: str, object_version: str, *, namespace: StorageNamespace
    ) -> None: ...


class CloudObjectClient(Protocol):
    """Minimal private object-storage client interface (e.g., private GCS bucket)."""

    def put_private_object(self, bucket: str, key: str, data: bytes, *, sha256_hex: str) -> str: ...

    def get_private_object(self, bucket: str, key: str, version: str) -> bytes: ...

    def delete_private_object(self, bucket: str, key: str, version: str) -> None: ...


def _validate_token(value: str, code: str) -> str:
    if not value or not _VALID_KEY_RE.fullmatch(value) or ".." in value:
        raise StorageError(code)
    return value


def _validate_namespace(namespace: str) -> StorageNamespace:
    if namespace not in _VALID_NAMESPACES:
        raise StorageError("invalid_namespace")
    return namespace  # type: ignore[return-value]


class LocalPrivateStorage:
    """Private filesystem object store using opaque UUID keys and atomic non-overwrite writes."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    def _resolve_object_path(
        self, namespace: StorageNamespace, object_key: str, object_version: str
    ) -> Path:
        ns = _validate_namespace(namespace)
        key = _validate_token(object_key, "invalid_object_key")
        version = _validate_token(object_version, "invalid_object_version")
        ns_root = (self._base_dir / ns).resolve()
        if not ns_root.is_relative_to(self._base_dir):
            raise StorageError("path_traversal")
        target = (ns_root / key / f"{version}.bin").resolve()
        if not target.is_relative_to(ns_root):
            raise StorageError("path_traversal")
        return target

    def store(self, data: bytes, *, namespace: StorageNamespace) -> StoredObject:
        if not data:
            raise StorageError("empty_object")
        ns = _validate_namespace(namespace)
        object_key = uuid4().hex
        object_version = uuid4().hex
        target = self._resolve_object_path(ns, object_key, object_version)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.parent.is_symlink():
                raise StorageError("path_traversal")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_BINARY"):
                flags |= os.O_BINARY
            fd = os.open(target, flags, 0o600)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
            except Exception:
                target.unlink(missing_ok=True)
                raise
        except FileExistsError:
            raise StorageError("object_exists") from None
        except StorageError:
            raise
        except OSError:
            raise StorageError("storage_io_error") from None

        digest = hashlib.sha256(data).digest()
        return StoredObject(
            object_key=object_key,
            object_version=object_version,
            digest=digest,
            byte_size=len(data),
        )

    def read_verified(
        self,
        object_key: str,
        object_version: str,
        expected_digest: bytes,
        *,
        namespace: StorageNamespace,
    ) -> bytes:
        target = self._resolve_object_path(namespace, object_key, object_version)
        if target.is_symlink():
            raise StorageError("path_traversal")
        try:
            data = target.read_bytes()
        except FileNotFoundError:
            raise StorageError("object_not_found") from None
        except OSError:
            raise StorageError("storage_io_error") from None
        actual = hashlib.sha256(data).digest()
        if not hmac.compare_digest(actual, expected_digest):
            raise StorageError("digest_mismatch")
        return data

    def delete(self, object_key: str, object_version: str, *, namespace: StorageNamespace) -> None:
        target = self._resolve_object_path(namespace, object_key, object_version)
        if target.is_symlink():
            raise StorageError("path_traversal")
        try:
            target.unlink(missing_ok=True)
        except OSError:
            raise StorageError("storage_io_error") from None


class CloudObjectStorage:
    """Private cloud object storage adapter with opaque keys and SHA-256 verification."""

    def __init__(self, bucket: str, client: CloudObjectClient) -> None:
        cleaned = bucket.strip()
        if not cleaned or "/" in cleaned or ".." in cleaned:
            raise StorageError("invalid_bucket")
        self._bucket = cleaned
        self._client = client

    def store(self, data: bytes, *, namespace: StorageNamespace) -> StoredObject:
        if not data:
            raise StorageError("empty_object")
        ns = _validate_namespace(namespace)
        object_key = f"{ns}/{uuid4().hex}"
        digest = hashlib.sha256(data).digest()
        try:
            version = self._client.put_private_object(
                self._bucket, object_key, data, sha256_hex=digest.hex()
            )
        except Exception:
            raise StorageError("storage_io_error") from None
        _validate_token(version, "invalid_object_version")
        return StoredObject(
            object_key=object_key,
            object_version=version,
            digest=digest,
            byte_size=len(data),
        )

    def read_verified(
        self,
        object_key: str,
        object_version: str,
        expected_digest: bytes,
        *,
        namespace: StorageNamespace,
    ) -> bytes:
        ns = _validate_namespace(namespace)
        if not object_key.startswith(f"{ns}/") or ".." in object_key:
            raise StorageError("invalid_object_key")
        _validate_token(object_version, "invalid_object_version")
        try:
            data = self._client.get_private_object(self._bucket, object_key, object_version)
        except FileNotFoundError:
            raise StorageError("object_not_found") from None
        except Exception:
            raise StorageError("storage_io_error") from None
        actual = hashlib.sha256(data).digest()
        if not hmac.compare_digest(actual, expected_digest):
            raise StorageError("digest_mismatch")
        return data

    def delete(self, object_key: str, object_version: str, *, namespace: StorageNamespace) -> None:
        ns = _validate_namespace(namespace)
        if not object_key.startswith(f"{ns}/") or ".." in object_key:
            raise StorageError("invalid_object_key")
        _validate_token(object_version, "invalid_object_version")
        try:
            self._client.delete_private_object(self._bucket, object_key, object_version)
        except Exception:
            raise StorageError("storage_io_error") from None


def build_storage(
    settings: Settings, *, cloud_client: CloudObjectClient | None = None
) -> DocumentStorage:
    if settings.medical_storage_backend == "local":
        return LocalPrivateStorage(settings.medical_storage_dir)
    if cloud_client is None:
        from predylics.storage.gcs import GoogleCloudStorageClient

        cloud_client = GoogleCloudStorageClient()
    return CloudObjectStorage(settings.medical_storage_bucket, cloud_client)
