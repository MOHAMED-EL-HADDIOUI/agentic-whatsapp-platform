"""NVIDIA API Catalog product extraction adapter."""

from collections.abc import Mapping
from typing import Self

from predylics.ai.chat import ChatCompletions

ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_MODEL = "meta/llama-3.3-70b-instruct"


class Nvidia(ChatCompletions):
    endpoint = ENDPOINT
    default_model = DEFAULT_MODEL
    provider_name = "NVIDIA"
    env_prefix = "NVIDIA"

    @classmethod
    def from_settings(cls, values: Mapping[str, str | None]) -> Self:
        base = (values.get("NVIDIA_BASE_URL") or "https://integrate.api.nvidia.com/v1").rstrip("/")
        if base not in {
            "https://integrate.api.nvidia.com",
            "https://integrate.api.nvidia.com/v1",
            ENDPOINT,
        }:
            raise ValueError("Invalid NVIDIA endpoint")
        model = values.get("MODEL_NVIDIA") or values.get("NVIDIA_MODEL") or cls.default_model
        return super().from_settings(
            {"NVIDIA_API_KEY": values.get("NVIDIA_API_KEY"), "NVIDIA_MODEL": model}
        )
