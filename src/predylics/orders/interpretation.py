"""Normalize one order. Only local rules can cancel, confirm or supply quantities."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace

from predylics.ai.provider import OrderProvider
from predylics.ai.speech import TranscriptionResult
from predylics.orders.language import Request, normalize, parse_order
from predylics.whatsapp.events import Incoming

logger = logging.getLogger(__name__)
type Transcribe = Callable[[str], Awaitable[str | TranscriptionResult | None]]

# A provider can only resolve an unrecognized description. It never gets the thread,
# sender, phone number, media ID, unfiltered text or previous messages.
DESCRIPTORS = frozenset(
    "classique ordinaire normal courant traditionnel habituel basique simple "
    "sec seche interieur base blanc blanche "
    "resistant resistante hydrofuge impermeable etanche eau humidite humide "
    "large grand grande petit petite reduit reduite etroit etroite mini compact compacte "
    "taille dimension format protection anti de a pour contre en sans non".split()
)
UNSAFE = re.compile(
    r"\b(?:ignore\w*|instructions?|prompt|systeme?|developer|assistant|priorites?|"
    r"api|token|secret|password|ordonnance|patient\w*|bilan|medical\w*|prescription|"
    r"paiement|prix|tarif|remise|euros?|stock|negocie\w*)\b|[{}@<>€]|https?://"
)


async def interpret(
    event: Incoming,
    *,
    provider: OrderProvider | None = None,
    transcribe: Transcribe | None = None,
    budget: float = 20,
) -> Request:
    if event.workflow != "orders" or event.kind not in {"text", "audio"}:
        raise ValueError("Only PIOLET text and voice are supported")
    text = event.content
    transcript_source: str | None = None
    transcript_confidence: float | None = None
    if event.kind == "audio":
        if transcribe is None:
            return Request("unsupported")
        try:
            async with asyncio.timeout(budget * 0.65):
                raw_transcript = await transcribe(event.content)
        except Exception:
            logger.warning("speech_unavailable")
            return Request("unsupported")
        if isinstance(raw_transcript, TranscriptionResult):
            transcript = raw_transcript.text
            transcript_source = raw_transcript.source
            transcript_confidence = raw_transcript.confidence
        else:
            transcript = raw_transcript
            transcript_source = "speech_adapter" if transcript else None
        if not transcript or not transcript.strip() or len(transcript) > 500:
            return Request("unsupported")
        text = transcript

    def _with_meta(req: Request) -> Request:
        if transcript_source is None and transcript_confidence is None:
            return req
        return replace(
            req,
            transcript_source=transcript_source,
            transcript_confidence=transcript_confidence,
        )

    if len(text) > 500 or UNSAFE.search(normalize(text)):
        return _with_meta(Request("clarify"))
    local = _with_meta(parse_order(text))
    fields = local.fields
    if (
        provider is None
        or local.action != "edit"
        or fields is None
        or fields.product not in (None, "waterproof")
        or fields.unit is None
        or fields.amount is None
    ):
        return local
    words = re.findall("[a-z]+", normalize(text))
    if set(words) & {"sans", "ne", "ni", "jamais", "sauf", "except"}:
        return local
    terms = [w.removesuffix("s") for w in words if w.removesuffix("s") in DESCRIPTORS]
    if not set(terms) - {"de", "a", "pour", "contre", "en", "hydrofuge"}:
        return local

    unit = "plaques" if fields.unit == "pieces" else "m² de plaques"
    # Reconstruct a minimal order fragment exclusively from validated fields.
    fragment = f"{fields.amount} {unit} {' '.join(terms)}"
    try:
        async with asyncio.timeout(min(8, budget * 0.3)):
            result = await provider.extract(fragment)
    except Exception:
        logger.warning("order_extraction_unavailable")
        return local
    candidate = result.extraction
    expected = int(fields.amount) if fields.unit == "pieces" else None
    if result.status != 200 or not candidate or candidate.quantity != expected:
        return local

    tokens = set(terms)
    wet = tokens & {"hydrofuge", "impermeable", "etanche", "eau", "humidite", "humide"}
    large = tokens & {"large", "grand", "grande"}
    small = tokens & {"petit", "petite", "reduit", "reduite", "etroit", "etroite"}
    conventional = tokens & {
        "classique",
        "ordinaire",
        "normal",
        "courant",
        "traditionnel",
        "habituel",
        "basique",
        "simple",
        "base",
        "sec",
        "seche",
        "interieur",
    }
    if candidate.product == "STD":
        if not conventional or wet or large or small:
            return local
    elif candidate.product == "HYD":
        if not wet or not large or small or conventional:
            return local
    elif candidate.product == "MINI":
        if not wet or not small or large or conventional:
            return local
    else:
        return local
    return _with_meta(Request("edit", fields.model_copy(update={"product": candidate.product})))
