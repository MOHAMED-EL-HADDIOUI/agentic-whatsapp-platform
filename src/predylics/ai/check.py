"""Run a configuration check, or explicitly request a single synthetic extraction."""

import argparse
import asyncio
import json
import logging
import time
from pathlib import Path

import httpx

from predylics.ai.config import PROVIDERS, configured_provider
from predylics.ai.provider import Extraction, Result

SAMPLE = "Bonjour, je souhaite commander cinq plaques hydrofuges grand format."


def report(result: Result) -> dict[str, object]:
    return {
        "http_status": result.status,
        "latency_ms": result.latency_ms,
        "returned_model": result.model,
        "usage": result.usage or None,
        "parsed": result.extraction is not None,
        "matches_expected": result.extraction == Extraction(product="HYD", quantity=5),
        "extraction": result.extraction.model_dump() if result.extraction else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    parser.add_argument("--live", action="store_true", help="Send one fixed synthetic message")
    args = parser.parse_args()
    # Never emit provider diagnostics or environment parsing details.
    logging.disable(logging.CRITICAL)
    try:
        provider = configured_provider(args.provider, Path(".env"))
    except (OSError, ValueError):
        print(f"Check {args.provider.upper()}_API_KEY, URL and model. No request sent.")
        return 2
    if not args.live:
        print("Provider configuration loaded. No request sent.")
        return 0
    start = time.perf_counter()
    try:
        result = asyncio.run(provider.extract(SAMPLE))
    except (httpx.HTTPError, OSError, ValueError):
        print(
            json.dumps(
                {
                    "http_status": None,
                    "latency_ms": round((time.perf_counter() - start) * 1000),
                    "parsed": False,
                }
            )
        )
        return 1
    summary = report(result)
    print(json.dumps(summary))
    return 0 if summary["matches_expected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
