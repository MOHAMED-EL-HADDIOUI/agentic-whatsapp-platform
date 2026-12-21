"""Official Meta WhatsApp Cloud API HTTP client and messaging/medical adapters.

Never logs access tokens, phone numbers, message bodies or PDF contents.
Distinguishes definite pre-send failures (WhatsAppPreSendError / NotSent) from ambiguous
send outcomes (WhatsAppAmbiguousError -> UNKNOWN, never blindly retried).
"""

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from predylics.config import Settings
from predylics.messaging.dispatch import NotSent
from predylics.messaging.envelopes import Reply
from predylics.prescriptions.dispatch import DocumentDispatch
from predylics.prescriptions.handler import MediaFetchError

_SAFE_MEDIA_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_DIGITS_RE = re.compile(r"^[0-9]{1,128}$")
_ALLOWED_MEDIA_HOSTS = frozenset({"lookaside.fbsbx.com", "graph.facebook.com"})


class WhatsAppError(Exception):
    """Base error with safe reason code and optional HTTP status (never embeds tokens/PII)."""

    def __init__(
        self,
        reason_code: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.status_code = status_code
        self.retry_after = retry_after


class WhatsAppPreSendError(NotSent, WhatsAppError):
    """Definite pre-send failure: the provider did not send the message to the recipient."""

    def __init__(
        self,
        reason_code: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        WhatsAppError.__init__(self, reason_code, status_code=status_code, retry_after=retry_after)


class WhatsAppAmbiguousError(WhatsAppError):
    """Uncertain outcome after request may have reached provider; must become UNKNOWN."""


class WhatsAppMediaError(WhatsAppError):
    """Media lookup, validation, or download failure."""


@dataclass(frozen=True, slots=True)
class MediaMetadata:
    media_id: str
    url: str = field(repr=False)
    mime_type: str
    sha256: str | None = None
    file_size: int | None = None


@dataclass(frozen=True, slots=True)
class DownloadedMedia:
    media_id: str
    mime_type: str
    data: bytes = field(repr=False)
    sha256_hex: str


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _validate_digits(value: str, reason_code: str) -> str:
    cleaned = value.strip()
    if not _DIGITS_RE.fullmatch(cleaned):
        raise WhatsAppPreSendError(reason_code)
    return cleaned


def _validate_media_id(media_id: str) -> str:
    if not _SAFE_MEDIA_ID_RE.fullmatch(media_id) or ".." in media_id:
        raise WhatsAppMediaError("unsafe_media_id")
    return media_id


class WhatsAppCloudClient:
    """Async Graph API client for WhatsApp Cloud API messages and media."""

    def __init__(
        self,
        *,
        access_token: str,
        api_version: str = "v22.0",
        api_base_url: str = "https://graph.facebook.com",
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not access_token or not access_token.strip():
            raise ValueError("WHATSAPP_ACCESS_TOKEN is required")
        cleaned_base = api_base_url.strip().rstrip("/")
        parsed_base = urlparse(cleaned_base)
        if parsed_base.scheme != "https" or not parsed_base.hostname:
            raise ValueError("WHATSAPP_API_BASE_URL must be an HTTPS URL")
        if not re.fullmatch(r"v[0-9]+\.[0-9]+", api_version):
            raise ValueError("WHATSAPP_API_VERSION must match v<major>.<minor>")

        self._token = access_token.strip()
        self._api_version = api_version
        self._api_base_url = cleaned_base
        self._allowed_hosts = _ALLOWED_MEDIA_HOSTS | {parsed_base.hostname.lower()}
        self._timeout = httpx.Timeout(timeout, connect=min(5.0, timeout))
        self._transport = transport

    @classmethod
    def from_settings(
        cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> "WhatsAppCloudClient":
        settings.require_cloud_api()
        assert settings.whatsapp_access_token is not None
        return cls(
            access_token=settings.whatsapp_access_token.get_secret_value(),
            api_version=settings.whatsapp_api_version,
            api_base_url=settings.whatsapp_api_base_url,
            timeout=settings.whatsapp_request_timeout,
            transport=transport,
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def _endpoint(self, path: str) -> str:
        return f"{self._api_base_url}/{self._api_version}/{path.lstrip('/')}"

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=False,
            transport=self._transport,
        )

    def _classify_send_response(self, response: httpx.Response) -> str:
        status = response.status_code
        if status == 429:
            raise WhatsAppPreSendError(
                "rate_limited",
                status_code=status,
                retry_after=_parse_retry_after(response.headers.get("retry-after")),
            )
        if 400 <= status < 500:
            code = "auth_error" if status in (401, 403) else "provider_rejected"
            raise WhatsAppPreSendError(code, status_code=status)
        if status >= 500 or status in (301, 302, 303, 307, 308):
            raise WhatsAppAmbiguousError("provider_server_error", status_code=status)
        if status != 200:
            raise WhatsAppAmbiguousError("unexpected_http_status", status_code=status)

        try:
            body = response.json()
        except ValueError:
            raise WhatsAppAmbiguousError("invalid_provider_json", status_code=status) from None

        messages = body.get("messages") if isinstance(body, dict) else None
        if isinstance(messages, list) and messages:
            first = messages[0]
            if isinstance(first, dict):
                msg_id = first.get("id")
                if isinstance(msg_id, str) and msg_id.strip():
                    return msg_id.strip()
        raise WhatsAppAmbiguousError("missing_provider_message_id", status_code=status)

    async def send_text(
        self, phone_number_id: str, *, recipient_whatsapp_id: str, text: str
    ) -> str:
        """Send an individual WhatsApp text message and return the provider message ID."""
        biz = _validate_digits(phone_number_id, "invalid_business_id")
        recipient = _validate_digits(recipient_whatsapp_id, "invalid_recipient")
        if not text or not text.strip():
            raise WhatsAppPreSendError("empty_text")
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        try:
            async with self._client() as client:
                response = await client.post(
                    self._endpoint(f"{biz}/messages"),
                    headers=self._headers(),
                    json=payload,
                )
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise WhatsAppPreSendError("connect_failed") from None
        except (
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.PoolTimeout,
            httpx.RemoteProtocolError,
            httpx.HTTPError,
            TimeoutError,
        ):
            raise WhatsAppAmbiguousError("send_timeout_ambiguous") from None
        return self._classify_send_response(response)

    async def upload_media(
        self, phone_number_id: str, *, data: bytes, mime_type: str, filename: str
    ) -> str:
        """Upload a private document to Meta Graph API before sending. Safe to retry on failure."""
        biz = _validate_digits(phone_number_id, "invalid_business_id")
        if not data:
            raise WhatsAppPreSendError("empty_media")
        try:
            async with self._client() as client:
                response = await client.post(
                    self._endpoint(f"{biz}/media"),
                    headers=self._headers(),
                    data={"messaging_product": "whatsapp", "type": mime_type},
                    files={"file": (filename, data, mime_type)},
                )
        except (httpx.HTTPError, TimeoutError):
            raise WhatsAppPreSendError("media_upload_failed") from None

        status = response.status_code
        if status == 429:
            raise WhatsAppPreSendError(
                "rate_limited",
                status_code=status,
                retry_after=_parse_retry_after(response.headers.get("retry-after")),
            )
        if status != 200:
            code = "auth_error" if status in (401, 403) else "media_upload_rejected"
            raise WhatsAppPreSendError(code, status_code=status)
        try:
            body = response.json()
        except ValueError:
            raise WhatsAppPreSendError("invalid_upload_response", status_code=status) from None
        media_id = body.get("id") if isinstance(body, dict) else None
        if not isinstance(media_id, str) or not media_id.strip():
            raise WhatsAppPreSendError("missing_uploaded_media_id", status_code=status)
        return media_id.strip()

    async def send_document_message(
        self,
        phone_number_id: str,
        *,
        recipient_whatsapp_id: str,
        media_id: str,
        filename: str = "prescription.pdf",
        caption: str | None = None,
    ) -> str:
        """Send an already-uploaded PDF document message and return the provider message ID."""
        biz = _validate_digits(phone_number_id, "invalid_business_id")
        recipient = _validate_digits(recipient_whatsapp_id, "invalid_recipient")
        safe_media_id = _validate_media_id(media_id)
        document_obj: dict[str, str] = {"id": safe_media_id, "filename": filename}
        if caption:
            document_obj["caption"] = caption
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "document",
            "document": document_obj,
        }
        try:
            async with self._client() as client:
                response = await client.post(
                    self._endpoint(f"{biz}/messages"),
                    headers=self._headers(),
                    json=payload,
                )
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise WhatsAppPreSendError("connect_failed") from None
        except (
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.PoolTimeout,
            httpx.RemoteProtocolError,
            httpx.HTTPError,
            TimeoutError,
        ):
            raise WhatsAppAmbiguousError("send_timeout_ambiguous") from None
        return self._classify_send_response(response)

    async def get_media_metadata(self, media_id: str) -> MediaMetadata:
        """Retrieve authenticated media download URL and metadata from Graph API."""
        safe_id = _validate_media_id(media_id)
        try:
            async with self._client() as client:
                response = await client.get(
                    self._endpoint(safe_id),
                    headers=self._headers(),
                )
        except (httpx.HTTPError, TimeoutError):
            raise WhatsAppMediaError("media_metadata_failed") from None

        if response.status_code == 404:
            raise WhatsAppMediaError("media_not_found", status_code=404)
        if response.status_code == 429:
            raise WhatsAppMediaError(
                "rate_limited",
                status_code=429,
                retry_after=_parse_retry_after(response.headers.get("retry-after")),
            )
        if response.status_code != 200:
            raise WhatsAppMediaError("media_metadata_rejected", status_code=response.status_code)

        try:
            body = response.json()
        except ValueError:
            raise WhatsAppMediaError("invalid_media_metadata") from None
        if not isinstance(body, dict):
            raise WhatsAppMediaError("invalid_media_metadata")

        url = body.get("url")
        mime_type = body.get("mime_type")
        if not isinstance(url, str) or not isinstance(mime_type, str):
            raise WhatsAppMediaError("invalid_media_metadata")

        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.hostname.lower() not in self._allowed_hosts
        ):
            raise WhatsAppMediaError("untrusted_media_host")

        raw_size = body.get("file_size")
        file_size = raw_size if isinstance(raw_size, int) and raw_size >= 0 else None
        raw_sha = body.get("sha256")
        sha256 = raw_sha.lower() if isinstance(raw_sha, str) and len(raw_sha) == 64 else None
        return MediaMetadata(
            media_id=safe_id,
            url=url,
            mime_type=mime_type.strip().lower(),
            sha256=sha256,
            file_size=file_size,
        )

    async def download_media(
        self,
        media_id: str,
        *,
        max_bytes: int,
        allowed_mime_prefixes: tuple[str, ...],
    ) -> DownloadedMedia:
        """Fetch metadata, enforce MIME and size bounds, download bytes and verify SHA-256."""
        meta = await self.get_media_metadata(media_id)
        base_mime = meta.mime_type.split(";", 1)[0].strip()
        if not any(
            base_mime == prefix or base_mime.startswith(prefix) for prefix in allowed_mime_prefixes
        ):
            raise WhatsAppMediaError("unsupported_media_type")
        if meta.file_size is not None and meta.file_size > max_bytes:
            raise WhatsAppMediaError("file_too_large")

        buffer = bytearray()
        try:
            async with self._client() as client:
                async with client.stream("GET", meta.url, headers=self._headers()) as response:
                    if response.status_code != 200:
                        raise WhatsAppMediaError(
                            "media_download_rejected", status_code=response.status_code
                        )
                    async for chunk in response.aiter_bytes(65536):
                        if len(buffer) + len(chunk) > max_bytes:
                            raise WhatsAppMediaError("file_too_large")
                        buffer.extend(chunk)
        except WhatsAppMediaError:
            raise
        except (httpx.HTTPError, TimeoutError):
            raise WhatsAppMediaError("media_download_failed") from None

        if not buffer:
            raise WhatsAppMediaError("empty_file")
        raw = bytes(buffer)
        actual_sha = hashlib.sha256(raw).hexdigest()
        if meta.sha256 is not None and not hmac.compare_digest(actual_sha, meta.sha256):
            raise WhatsAppMediaError("media_digest_mismatch")
        return DownloadedMedia(
            media_id=meta.media_id,
            mime_type=meta.mime_type,
            data=raw,
            sha256_hex=actual_sha,
        )


class WhatsAppTextTransport:
    """Adapter connecting messaging.dispatch.Transport to WhatsAppCloudClient."""

    def __init__(self, client: WhatsAppCloudClient) -> None:
        self._client = client

    async def send(self, business: str, reply: Reply) -> str:
        return await self._client.send_text(
            business, recipient_whatsapp_id=reply.recipient, text=reply.text
        )


class WhatsAppDocumentTransport:
    """Adapter connecting prescriptions.dispatch.DocumentTransport to WhatsAppCloudClient."""

    def __init__(self, client: WhatsAppCloudClient) -> None:
        self._client = client

    async def send_document(self, dispatch: DocumentDispatch) -> str:
        media_id = await self._client.upload_media(
            dispatch.business_id,
            data=dispatch.document_bytes,
            mime_type="application/pdf",
            filename=dispatch.filename,
        )
        return await self._client.send_document_message(
            dispatch.business_id,
            recipient_whatsapp_id=dispatch.recipient_whatsapp_id,
            media_id=media_id,
            filename=dispatch.filename,
        )


class WhatsAppPdfMediaFetcher:
    """Adapter connecting prescriptions.handler.MediaFetcher to WhatsAppCloudClient."""

    def __init__(self, client: WhatsAppCloudClient, *, max_bytes: int) -> None:
        self._client = client
        self._max_bytes = max_bytes

    async def fetch_pdf(self, business_id: str, media_id: str) -> bytes:
        _ = business_id
        try:
            downloaded = await self._client.download_media(
                media_id,
                max_bytes=self._max_bytes,
                allowed_mime_prefixes=("application/pdf",),
            )
            return downloaded.data
        except WhatsAppMediaError as exc:
            raise MediaFetchError(exc.reason_code) from None
