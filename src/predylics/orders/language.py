"""Small deterministic French grammar. Only a whole-message confirmation may reserve stock."""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

type Unit = Literal["area", "pieces"]
type Selection = Literal["STD", "HYD", "MINI", "waterproof", "conflict"]


class Draft(BaseModel):
    product: Selection | None = None
    amount: Decimal | None = Field(default=None, gt=0, le=1_000_000)
    unit: Unit | None = None


@dataclass(frozen=True)
class Request:
    action: Literal["edit", "cancel", "confirm", "clarify", "unsupported", "invalid"]
    fields: Draft | None = None
    version: int | None = None
    transcript_source: str | None = field(default=None, compare=False)
    transcript_confidence: float | None = field(default=None, compare=False)


def _cardinals() -> dict[str, int]:
    names = (
        "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize "
        "quatorze quinze seize"
    ).split() + ["dix sept", "dix huit", "dix neuf"]
    for base, tens in enumerate(["vingt", "trente", "quarante", "cinquante", "soixante"], 2):
        for n in range(20 if base == 6 else 10):
            joiner = " et " if n in (1, 11) else " "
            names.append(tens + joiner + names[n] if n else tens)
    names.extend(["quatre vingt"] + ["quatre vingt " + word for word in names[1:20]])
    values = {word: n for n, word in enumerate(names)}
    values.update({"une": 1, "quatre vingts": 80, "cent": 100})
    values.update({name + "e": n for name, n in values.items() if name.endswith(" un")})
    return values


NUMBERS = _cardinals()
NUMBER = re.compile(
    r"(?<!\w)(?:-?\d+(?:[.,]\d+)?|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")(?!\w)"
)
AREA = re.compile(r"\b(?:m2|m 2|m carres?|metres? carres?)\b")
PIECES = re.compile(r"\b(?:pieces?|plaques?|panneaux?|unites?|pcs?)\b")
CONFIRM = re.compile(r"je valide le devis (?:(?:n°|no |numero |n ) *)?(.+)")


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", value)
    value = re.sub(r"(?<=\d)(?=m2\b)", " ", value)
    return " ".join(value.split()).rstrip(" .!")


def _product(text: str) -> Selection | None:
    standard = re.search(r"\b(?:std|standards?)\b", text)
    large = re.search(r"\b(?:hyd|grands? formats?)\b", text)
    compact = re.search(r"\b(?:mini|compacte?s?|petits? formats?)\b", text)
    waterproof = re.search(r"\bhydrofuges?\b", text)
    if (standard and (large or compact or waterproof)) or (large and compact):
        return "conflict"
    if standard:
        return "STD"
    if compact:
        return "MINI"
    if large:
        return "HYD"
    return "waterproof" if waterproof else None


def parse_order(value: str) -> Request:
    if len(value) > 500:
        return Request("clarify")
    text = normalize(value)
    if text in {"annuler", "annule", "j'annule", "annuler le devis", "j’annule"}:
        return Request("cancel")
    if re.search(r"\bdevis (?:n° ?)?\d+\b", text) and "valide" not in text:
        return Request("clarify")
    if confirmation := CONFIRM.fullmatch(text):
        reference = confirmation[1]
        version = (
            int(reference) if re.fullmatch(r"[0-9]{1,9}", reference) else NUMBERS.get(reference)
        )
        if version:
            return Request("confirm", version=version)
    if re.search(r"\b(?:valid\w*|confirm\w*|annul\w*|pas|aucun|ni|sauf)\b", text):
        return Request("clarify")
    text = re.sub(r"\bun devis (?:pour|de)\b", " ", text)
    product = _product(text)
    area = bool(AREA.search(text))
    pieces = bool(PIECES.search(text))
    unit: Unit | None = "area" if area else "pieces" if pieces else None
    remaining = AREA.sub(" ", text)
    matches = NUMBER.findall(remaining)
    if not (product or unit or matches or re.search(r"\b(?:modifier|changer|finalement)\b", text)):
        return Request("clarify")
    if (
        len(matches) > 1
        or re.search(r"[-−/]|\b(?:moins|virgule|demi|ou)\b", remaining)
        or re.search(r"(?<!\d)[.,]\d", remaining)
        or re.search(r"\d", NUMBER.sub("", remaining))
    ):
        return Request("invalid")
    amount = None
    if matches:
        token = matches[0]
        amount = Decimal(NUMBERS[token]) if token in NUMBERS else Decimal(token.replace(",", "."))
        if (
            not 0 < amount <= 1_000_000
            or amount.as_tuple().exponent < -4
            or (unit == "pieces" and amount != amount.to_integral_value())
        ):
            return Request("invalid")
    return Request("edit", Draft(product=product, amount=amount, unit=unit))
