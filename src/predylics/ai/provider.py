"""Provider-neutral order extraction with strictly constrained outputs."""

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    product: Literal["STD", "HYD", "MINI"] | None
    quantity: int | None = Field(ge=1, le=1_000_000)


@dataclass(frozen=True)
class Result:
    status: int
    latency_ms: int
    model: str | None
    usage: dict[str, int]
    extraction: Extraction | None


class OrderProvider(Protocol):
    async def extract(self, text: str) -> Result: ...
