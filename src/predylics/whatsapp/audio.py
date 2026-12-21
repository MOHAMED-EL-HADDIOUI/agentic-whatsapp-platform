"""WhatsApp Cloud API audio retrieval, format validation, decoding and speech bridging."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from predylics.ai.speech import SUPPORTED_AUDIO_FORMATS, TranscriptionResult, decode
from predylics.whatsapp.client import WhatsAppCloudClient, WhatsAppMediaError

logger = logging.getLogger(__name__)

type AudioDecoder = Callable[[bytes, str], Awaitable[bytes]]
type SpeechRecognizer = Callable[[bytes], str | TranscriptionResult | None]

SUPPORTED_AUDIO_MIMES: tuple[str, ...] = tuple(SUPPORTED_AUDIO_FORMATS.keys())


def validate_audio_bytes(data: bytes, mime_type: str, *, max_bytes: int) -> str:
    """Validate audio payload size and container signature; return normalized FFmpeg format."""
    if not data or len(data) > max_bytes:
        raise ValueError("Invalid audio size")
    base_mime = mime_type.split(";", 1)[0].strip().lower()
    fmt = SUPPORTED_AUDIO_FORMATS.get(base_mime)
    if fmt is None:
        raise ValueError("Unsupported audio MIME type")
    if fmt == "ogg":
        if not data.startswith(b"OggS") or b"OpusHead" not in data[:256]:
            raise ValueError("Expected Ogg Opus audio")
    elif fmt == "amr":
        if not data.startswith(b"#!AMR"):
            raise ValueError("Expected AMR audio")
    elif fmt == "mp4":
        if len(data) < 12 or b"ftyp" not in data[:16]:
            raise ValueError("Expected MP4/M4A audio")
    return fmt


async def _default_decode(data: bytes, fmt: str) -> bytes:
    return await decode(data, fmt=fmt)


class WhatsAppAudioTranscriber:
    """Downloads voice notes via WhatsApp Cloud API, validates, decodes, and runs speech STT."""

    def __init__(
        self,
        client: WhatsAppCloudClient,
        recognize: SpeechRecognizer,
        *,
        max_bytes: int = 4 * 1024 * 1024,
        source_name: str = "whatsapp_cloud_speech",
        decoder: AudioDecoder = _default_decode,
    ) -> None:
        self._client = client
        self._recognize = recognize
        self._max_bytes = max_bytes
        self._source_name = source_name
        self._decoder = decoder

    async def __call__(self, media_id: str) -> TranscriptionResult | None:
        try:
            downloaded = await self._client.download_media(
                media_id,
                max_bytes=self._max_bytes,
                allowed_mime_prefixes=SUPPORTED_AUDIO_MIMES,
            )
            fmt = validate_audio_bytes(
                downloaded.data, downloaded.mime_type, max_bytes=self._max_bytes
            )
            wav = await self._decoder(downloaded.data, fmt)
            raw = await asyncio.to_thread(self._recognize, wav)
        except (WhatsAppMediaError, ValueError, OSError):
            logger.warning("whatsapp_audio_unavailable")
            return None

        if raw is None:
            return None
        if isinstance(raw, TranscriptionResult):
            cleaned = raw.text.strip()
            if not cleaned:
                return None
            return TranscriptionResult(
                text=cleaned,
                source=raw.source or self._source_name,
                confidence=raw.confidence,
            )
        cleaned = raw.strip()
        if not cleaned:
            return None
        return TranscriptionResult(text=cleaned, source=self._source_name, confidence=None)
