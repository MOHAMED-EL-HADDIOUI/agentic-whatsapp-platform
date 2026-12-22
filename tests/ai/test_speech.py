"""Exercise local audio handling without downloading weights or contacting providers."""

import asyncio
import io
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from predylics.ai.speech import MAX_BYTES, RATE, LocalSpeech, read_note


def tone(seconds: int) -> bytes:
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg needed for Ogg conversion")
    return subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-c:a",
            "libopus",
            "-f",
            "ogg",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    ).stdout


@pytest.mark.parametrize("media", ["../unsafe", "bad/id", "https://invalid", "long" * 50])
def test_only_local_media_ids(tmp_path: Path, media: str) -> None:
    with pytest.raises(ValueError):
        read_note(tmp_path, media)


@pytest.mark.parametrize("payload", [b"not audio", b"OggSOpusHead" + bytes(MAX_BYTES)])
def test_invalid_audio_rejected(tmp_path: Path, payload: bytes) -> None:
    (tmp_path / "test.ogg").write_bytes(payload)
    with pytest.raises(ValueError):
        read_note(tmp_path, "test")


def test_ogg_is_converted_before_recognition(tmp_path: Path) -> None:
    (tmp_path / "test.ogg").write_bytes(tone(1))

    def recognizer(data: bytes) -> str:
        with wave.open(io.BytesIO(data)) as audio:
            assert audio.getnchannels() == 1 and audio.getframerate() == RATE
            assert audio.getnframes() == RATE
        return "cinq plaques"

    speech = LocalSpeech(tmp_path, recognizer)
    assert asyncio.run(speech("test")) == "cinq plaques"


def test_long_note_is_rejected_without_transcribing_prefix(tmp_path: Path) -> None:
    (tmp_path / "test.ogg").write_bytes(tone(32))
    recognizer = Mock()
    with pytest.raises(ValueError):
        asyncio.run(LocalSpeech(tmp_path, recognizer)("test"))
    recognizer.assert_not_called()


@pytest.mark.parametrize(
    ("probability", "silence", "accepted"),
    [
        (0.94, 0.01, True),
        (0.5, 0.02, False),
        (0.99, 0.91, False),
    ],
)
def test_recognition_requires_confident_words(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    probability: float,
    silence: float,
    accepted: bool,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: name)
    for filename in ("model.bin", "tokenizer.json"):
        (tmp_path / filename).touch()
    factory = Mock()
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=factory))
    phrase = "Je valide le devis deux"
    segment = SimpleNamespace(
        text=phrase, no_speech_prob=silence, words=[SimpleNamespace(probability=probability)]
    )
    factory.return_value.transcribe.return_value = ([segment], None)
    speech = LocalSpeech.from_model(tmp_path, tmp_path)
    assert speech.recognize(b"test") == (phrase if accepted else None)
    assert factory.call_args.kwargs["local_files_only"] is True
    assert factory.return_value.transcribe.call_args.kwargs["language"] == "fr"


def test_recognition_accepts_natural_multiword_french_mean_confidence_and_decodes_wav(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: name)
    for filename in ("model.bin", "tokenizer.json"):
        (tmp_path / filename).touch()
    factory = Mock()
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=factory))
    phrase = "Il me faut 7 m carrés de plaques standard."
    segment = SimpleNamespace(
        text=phrase,
        no_speech_prob=0.01,
        words=[
            SimpleNamespace(probability=0.92),
            SimpleNamespace(probability=0.58),
            SimpleNamespace(probability=0.88),
        ],
    )
    factory.return_value.transcribe.return_value = ([segment], None)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "uncompressed"))
        wav.writeframes(b"\x00\x00" * 160)
    speech = LocalSpeech.from_model(tmp_path, tmp_path)
    assert speech.recognize(buf.getvalue()) == phrase
    audio_arg = factory.return_value.transcribe.call_args.args[0]
    if hasattr(audio_arg, "shape"):
        assert audio_arg.shape == (160,)
