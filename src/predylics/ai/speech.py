"""Offline French speech recognition for staged Ogg/Opus voice notes."""

import asyncio
import io
import re
import shutil
import threading
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

MAX_BYTES = 4 * 1024 * 1024
RATE = 16000
SECONDS = 30

SUPPORTED_AUDIO_FORMATS: dict[str, str] = {
    "audio/ogg": "ogg",
    "audio/opus": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "mp4",
    "audio/aac": "aac",
    "audio/amr": "amr",
}


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    """Speech transcript paired with source and aggregate confidence metadata."""

    text: str = field(repr=False)
    source: str
    confidence: float | None = None


def read_note(directory: Path, media_id: str) -> bytes:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", media_id):
        raise ValueError("Invalid media identifier")
    path = (directory / f"{media_id}.ogg").resolve(strict=True)
    if path.parent != directory or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Invalid local voice file")
    with path.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not data.startswith(b"OggS") or b"OpusHead" not in data[:256]:
        raise ValueError("Expected Ogg Opus audio")
    return data


async def decode(data: bytes, *, fmt: str = "ogg") -> bytes:
    if fmt not in set(SUPPORTED_AUDIO_FORMATS.values()):
        raise ValueError("Unsupported audio container")
    # Decode only an in-memory audio stream. Reject long notes instead of accepting a
    # truncated sentence that might omit a negation or correction.
    process = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-v",
        "error",
        "-xerror",
        "-protocol_whitelist",
        "pipe",
        "-f",
        fmt,
        "-i",
        "pipe:0",
        "-map",
        "0:a:0",
        "-t",
        str(SECONDS + 1),
        "-ac",
        "1",
        "-ar",
        str(RATE),
        "-f",
        "s16le",
        "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        pcm, _ = await process.communicate(data)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode or not pcm or len(pcm) > RATE * SECONDS * 2:
        raise ValueError("Invalid audio or duration")
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", "uncompressed"))
        audio.writeframes(pcm)
    return output.getvalue()


class LocalSpeech:
    """The media directory contains staged test notes. No WhatsApp calls or downloads."""

    def __init__(self, directory: Path, recognize: Callable[[bytes], str | None]) -> None:
        self.directory = directory.resolve(strict=True)
        if not self.directory.is_dir() or not shutil.which("ffmpeg"):
            raise ValueError("Local voice notes require a directory and FFmpeg")
        self.recognize = recognize
        self._busy = threading.Lock()

    @classmethod
    def from_model(cls, directory: Path, model_path: Path) -> "LocalSpeech":
        from faster_whisper import WhisperModel

        folder = model_path.resolve(strict=True)
        if not all((folder / name).is_file() for name in ("model.bin", "tokenizer.json")):
            raise ValueError("A complete local model is required")
        model = WhisperModel(str(folder), device="cpu", compute_type="int8", local_files_only=True)

        def _audio_input(wav: bytes) -> object:
            if wav.startswith(b"RIFF"):
                try:
                    import numpy as np
                except ImportError:
                    return io.BytesIO(wav)

                with wave.open(io.BytesIO(wav), "rb") as audio:
                    pcm = audio.readframes(audio.getnframes())
                return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
            return io.BytesIO(wav)

        def recognize(wav: bytes) -> str | None:
            segments, _ = model.transcribe(
                _audio_input(wav),
                language="fr",
                word_timestamps=True,
                condition_on_previous_text=False,
            )
            parts = []
            for segment in segments:
                if not segment.words or not segment.no_speech_prob < 0.5:
                    return None
                mean_prob = sum(word.probability for word in segment.words) / len(segment.words)
                if mean_prob < 0.60:
                    return None
                parts.append(segment.text.strip())
            return " ".join(parts).strip() or None

        return cls(directory, recognize)

    def _recognize(self, wav: bytes) -> str | None:
        # A timed-out native inference may still be finishing in its thread.
        if not self._busy.acquire(blocking=False):
            return None
        try:
            return self.recognize(wav)
        finally:
            self._busy.release()

    async def __call__(self, media_id: str) -> str | None:
        data = await asyncio.to_thread(read_note, self.directory, media_id)
        wav = await decode(data)
        return await asyncio.to_thread(self._recognize, wav)
