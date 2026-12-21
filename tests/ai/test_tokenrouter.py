"""All requests use an in-memory transport and a synthetic credential."""

import json

import httpx
import pytest
from pydantic import SecretStr

from predylics.ai.provider import Extraction, OrderProvider
from predylics.ai.tokenrouter import DEFAULT_MODEL, ENDPOINT, TokenRouter

TEXT = "Bonjour, je souhaite commander cinq plaques hydrofuges grand format."


def test_missing_key_stops_before_any_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TOKENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Missing TokenRouter configuration"):
        TokenRouter.from_environment()


@pytest.mark.asyncio
@pytest.mark.parametrize("model", [DEFAULT_MODEL, "alternative-model"])
async def test_structured_extraction(model: str) -> None:
    def mock(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == ENDPOINT
        body = json.loads(request.content)
        assert body["model"] == model
        assert body["messages"][1] == {"role": "user", "content": TEXT}
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={
                "model": model,
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"product":"HYD","quantity":5}'},
                    }
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            },
        )

    provider: OrderProvider = TokenRouter(
        SecretStr("mock"), model=model, transport=httpx.MockTransport(mock)
    )
    result = await provider.extract(TEXT)
    assert result.model == model
    assert result.status == 200
    assert result.extraction == Extraction(product="HYD", quantity=5)
    assert result.usage["total_tokens"] == 30


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [307, 401, 429, 503])
async def test_one_attempt_without_redirects(status: int) -> None:
    calls = 0

    def mock(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            status,
            headers={"Location": "https://invalid.example"},
            json={"error": "untrusted text"},
        )

    provider = TokenRouter(SecretStr("mock"), transport=httpx.MockTransport(mock))
    result = await provider.extract(TEXT)
    assert calls == 1
    assert result.status == status
    assert result.model is None and result.usage == {} and result.extraction is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content",
    [
        "invalid JSON",
        '{"product":"HYD","quantity":5,"confirm":true}',
        '{"product":"HYD","quantity":-1}',
        '{"product":"HYD","quantity":"5"}',
        '{"product":"OTHER","quantity":5}',
    ],
)
async def test_invalid_content_is_discarded(content: str) -> None:
    def mock(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        )

    provider = TokenRouter(SecretStr("mock"), transport=httpx.MockTransport(mock))
    assert (await provider.extract(TEXT)).extraction is None
