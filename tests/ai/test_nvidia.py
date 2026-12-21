"""Exercise the NVIDIA wire format using local mocks and synthetic credentials only."""

import json
from pathlib import Path

import httpx
import pytest

from predylics.ai.check import SAMPLE, configured_provider, report
from predylics.ai.nvidia import ENDPOINT, Nvidia

MODEL = "qwen/qwen4-35b-a3b"


@pytest.fixture(autouse=True)
def clear_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("MODEL_NVIDIA", "NVIDIA_MODEL", "NVIDIA_API_KEY", "NVIDIA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


def test_nvidia_never_uses_tokenrouter_key(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("TOKENROUTER_API_KEY=mock", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing NVIDIA"):
        configured_provider("nvidia", path)


def test_untrusted_url_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NVIDIA_BASE_URL", "https://invalid.example/v1")
    monkeypatch.setenv("NVIDIA_API_KEY", "mock")
    with pytest.raises(ValueError, match="endpoint"):
        Nvidia.from_environment()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 307, 429])
async def test_single_nvidia_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    path = tmp_path / ".env"
    path.write_text(
        f"NVIDIA_API_KEY=mock-only\nMODEL_NVIDIA={MODEL}\n"
        "NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1/\n",
        encoding="utf-8",
    )
    sent = 0

    def mock(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        sent += 1
        assert str(request.url) == ENDPOINT
        assert request.headers["authorization"] == "Bearer mock-only"
        body = json.loads(request.content)
        assert body["model"] == MODEL
        assert body["messages"][1] == {"role": "user", "content": SAMPLE}
        if status != 200:
            return httpx.Response(
                status, headers={"location": "https://invalid.example"}, json={"error": "mock-only"}
            )
        return httpx.Response(
            status,
            json={
                "model": MODEL,
                "usage": {"total_tokens": 45},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"product":"HYD","quantity":5}'},
                    }
                ],
            },
        )

    transport = httpx.MockTransport(mock)
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: transport)
    result = report(await configured_provider("nvidia", path).extract(SAMPLE))
    assert sent == 1
    assert result["http_status"] == status
    assert result["matches_expected"] == (status == 200)
    assert "mock-only" not in json.dumps(result)
    if status == 200:
        assert result["returned_model"] == MODEL
        assert result["usage"] == {"total_tokens": 45}
