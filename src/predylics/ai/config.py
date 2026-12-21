"""Build only the explicitly selected adapter. Never fall back across providers."""

import os
from pathlib import Path

from dotenv import dotenv_values

from predylics.ai.nvidia import Nvidia
from predylics.ai.provider import OrderProvider
from predylics.ai.tokenrouter import TokenRouter

PROVIDERS = {"nvidia": Nvidia, "tokenrouter": TokenRouter}


def configured_provider(provider: str, path: Path) -> OrderProvider:
    adapter = PROVIDERS[provider]
    values = dotenv_values(path, encoding="utf-8-sig", interpolate=False) if path.is_file() else {}
    return adapter.from_settings({**values, **os.environ})
