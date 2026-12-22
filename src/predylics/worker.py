"""Worker supporting offline recording simulation (default) and opt-in WhatsApp Cloud API.

The medical workflow never receives an LLM or speech provider.
"""

import argparse
import asyncio
import logging
from functools import partial
from pathlib import Path
from typing import Literal

from asyncpg import PostgresError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from predylics.ai.config import PROVIDERS, configured_provider
from predylics.ai.provider import OrderProvider
from predylics.ai.speech import LocalSpeech
from predylics.config import Settings
from predylics.db.session import create_engine
from predylics.logging import configure_logging
from predylics.messaging.dispatch import RecordingTransport, Transport, dispatch_one
from predylics.messaging.processing import Handler, Sessions, process_one
from predylics.orders.handler import prepare_order
from predylics.orders.interpretation import Transcribe
from predylics.prescriptions.dispatch import (
    DocumentTransport,
    RecordingDocumentTransport,
    dispatch_one_medical,
)
from predylics.prescriptions.handler import LocalMediaFetcher, MediaFetcher, prepare_medical
from predylics.storage.store import DocumentStorage, build_storage
from predylics.whatsapp.audio import WhatsAppAudioTranscriber
from predylics.whatsapp.client import (
    WhatsAppCloudClient,
    WhatsAppDocumentTransport,
    WhatsAppPdfMediaFetcher,
    WhatsAppTextTransport,
)
from predylics.whatsapp.events import Incoming

logger = logging.getLogger("predylics.worker")
type TransportMode = Literal["recording", "whatsapp"]


async def simulate_medical(event: Incoming) -> None:
    # No-op medical stub retained for offline pipeline isolation tests.
    return None


def build_handlers(
    config: Settings,
    *,
    provider: OrderProvider | None = None,
    speech: Transcribe | None = None,
    sessions: Sessions | None = None,
    media_fetcher: MediaFetcher | None = None,
    storage: DocumentStorage | None = None,
) -> dict[str, Handler]:
    orders = partial(
        prepare_order,
        provider=provider,
        transcribe=speech,
        budget=min(30.0, config.worker_lease_seconds * 0.7),
    )
    if sessions is not None:
        # Strictly deterministic medical handler: receives neither LLM nor speech providers.
        prescriptions: Handler = partial(
            prepare_medical,
            sessions=sessions,
            config=config,
            fetcher=media_fetcher,
            storage=storage,
        )
    else:
        prescriptions = simulate_medical
    return {"orders": orders, "prescriptions": prescriptions}


async def run(
    *,
    once: bool = False,
    provider: OrderProvider | None = None,
    speech: Transcribe | None = None,
    media_dir: Path | None = None,
    transport_mode: TransportMode = "recording",
    speech_model: Path | None = None,
) -> None:
    config = Settings()
    if not config.message_encryption_key:
        raise SystemExit("Configure messaging before starting the worker")
    configure_logging(config.log_level)
    engine = create_engine(config)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    storage = build_storage(config)

    order_transport: Transport
    medical_transport: DocumentTransport
    fetcher: MediaFetcher | None
    effective_speech: Transcribe | None = speech

    if transport_mode == "whatsapp":
        try:
            wa_client = WhatsAppCloudClient.from_settings(config)
        except ValueError as exc:
            await engine.dispose()
            raise SystemExit(str(exc)) from None
        order_transport = WhatsAppTextTransport(wa_client)
        medical_transport = WhatsAppDocumentTransport(wa_client)
        fetcher = WhatsAppPdfMediaFetcher(wa_client, max_bytes=config.medical_pdf_max_bytes)
        if speech_model is not None and effective_speech is None:
            local = LocalSpeech.from_model(speech_model, speech_model)
            effective_speech = WhatsAppAudioTranscriber(
                wa_client,
                local._recognize,
                max_bytes=config.whatsapp_audio_max_bytes,
                source_name="faster_whisper",
            )
    else:
        order_transport = RecordingTransport()
        medical_transport = RecordingDocumentTransport()
        effective_media_dir = media_dir or config.medical_media_dir
        fetcher = (
            LocalMediaFetcher(effective_media_dir, max_bytes=config.medical_pdf_max_bytes)
            if effective_media_dir is not None
            else None
        )

    handlers = build_handlers(
        config,
        provider=provider,
        speech=effective_speech,
        sessions=sessions,
        media_fetcher=fetcher,
        storage=storage,
    )
    logger.info("worker_started")
    try:
        while True:
            try:
                processed = await process_one(sessions, config, handlers)
                dispatched_order = await dispatch_one(sessions, config, order_transport)
                dispatched_medical = await dispatch_one_medical(
                    sessions, config, storage, medical_transport
                )
                if once:
                    return
                if not (processed or dispatched_order or dispatched_medical):
                    await asyncio.sleep(0.5)
            except (SQLAlchemyError, PostgresError, OSError) as exc:
                logger.error("storage_failure", extra={"error_type": type(exc).__name__})
                if once:
                    raise SystemExit("Worker storage unavailable") from None
                await asyncio.sleep(2)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Run a single polling cycle")
    parser.add_argument(
        "--transport",
        choices=("recording", "whatsapp"),
        default="recording",
        help="Outbound/media transport mode (default: offline recording simulator)",
    )
    parser.add_argument(
        "--llm-provider",
        choices=PROVIDERS,
        help="Allow external requests for unresolved order descriptions",
    )
    parser.add_argument("--voice-dir", type=Path, help="Local directory of staged Ogg Opus notes")
    parser.add_argument("--speech-model", type=Path, help="Local faster-whisper model directory")
    parser.add_argument(
        "--medical-media-dir",
        type=Path,
        help="Local directory of staged synthetic medical PDF reports (<media_id>.pdf)",
    )
    args = parser.parse_args()
    if args.transport == "recording" and bool(args.voice_dir) != bool(args.speech_model):
        parser.error("Specify both --voice-dir and --speech-model in recording mode")
    try:
        llm = configured_provider(args.llm_provider, Path(".env")) if args.llm_provider else None
        stt = (
            LocalSpeech.from_model(args.voice_dir, args.speech_model)
            if args.voice_dir and args.speech_model
            else None
        )
    except (ImportError, OSError, ValueError, RuntimeError):
        parser.error("Check the selected provider, speech extra, FFmpeg and local model files")
    asyncio.run(
        run(
            once=args.once,
            provider=llm,
            speech=stt,
            media_dir=args.medical_media_dir,
            transport_mode=args.transport,
            speech_model=args.speech_model,
        )
    )
