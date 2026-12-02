import asyncio

import pytest
from typing import Self

from autopilot.config import Settings
from autopilot.providers.openrouter import (
    OpenRouterClient, OpenRouterError, OpenRouterNotConfigured,
)


def test_openrouter_requires_key_before_network_call() -> None:
    client = OpenRouterClient(Settings(_env_file=None, OPENROUTER_API_KEY=None))
    with pytest.raises(OpenRouterNotConfigured):
        asyncio.run(client.chat("Create a short test response"))



def test_openrouter_trims_whitespace_from_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "choices": [{"message": {"content": "ok"}}],
                "model": "test-model",
            }

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]) -> FakeResponse:
            assert headers["Authorization"] == "Bearer test-key"
            return FakeResponse()

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="  test-key\n")
    result = asyncio.run(OpenRouterClient(settings).chat("hello"))
    assert result.content == "ok"


def test_openrouter_rejects_control_characters_in_api_key() -> None:
    client = OpenRouterClient(Settings(_env_file=None, OPENROUTER_API_KEY="test\nkey"))
    with pytest.raises(OpenRouterNotConfigured, match="control character"):
        asyncio.run(client.chat("hello"))


def test_openrouter_retries_empty_response_and_joins_text_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    class FakeResponse:
        def __init__(self, content: object) -> None:
            self.content = content

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "choices": [{"message": {"content": self.content}}],
                "model": "test-model",
                "id": "test-request",
            }

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            nonlocal calls
            calls += 1
            if calls == 1:
                return FakeResponse(None)
            return FakeResponse([{"type": "text", "text": "valid response"}])

    async def no_wait(seconds: float) -> None:
        return None

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("autopilot.providers.openrouter.asyncio.sleep", no_wait)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="test-key")
    result = asyncio.run(OpenRouterClient(settings, max_attempts=2).chat("hello"))

    assert calls == 2
    assert result.content == "valid response"
    assert result.request_id == "test-request"


def test_openrouter_fails_after_bounded_empty_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"choices": [{"message": {"content": None}}], "model": "empty-model"}

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]) -> FakeResponse:
            return FakeResponse()

    async def no_wait(seconds: float) -> None:
        return None

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("autopilot.providers.openrouter.asyncio.sleep", no_wait)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="test-key")
    with pytest.raises(Exception, match="empty or non-text"):
        asyncio.run(OpenRouterClient(settings, max_attempts=2).chat("hello"))



def test_openrouter_stops_immediately_on_account_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    calls = 0

    class FakeResponse:
        def raise_for_status(self) -> None:
            request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
            response = httpx.Response(429, request=request, headers={"Retry-After": "3"})
            raise httpx.HTTPStatusError("rate limited", request=request, response=response)

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            nonlocal calls
            calls += 1
            return FakeResponse()

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="test-key")
    with pytest.raises(Exception, match="Stopped without trying other models"):
        asyncio.run(OpenRouterClient(settings, max_attempts=3).chat("hello"))

    assert calls == 1


def test_openrouter_blocks_paid_primary_model_before_network_call() -> None:
    settings = Settings(
        _env_file=None,
        OPENROUTER_API_KEY="test-key",
        OPENROUTER_MODEL="openai/gpt-4o",
    )
    client = OpenRouterClient(settings)
    with pytest.raises(OpenRouterError, match="Paid OpenRouter models are blocked"):
        client._model_chain()


def test_openrouter_allows_only_free_primary_and_fallback_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_FALLBACK_MODELS", "provider/free-model:free,provider/paid-model")
    settings = Settings(
        _env_file=None,
        OPENROUTER_API_KEY="test-key",
        OPENROUTER_MODEL="provider/primary:free",
    )
    assert OpenRouterClient(settings)._model_chain() == (
        "provider/primary:free", "provider/free-model:free"
    )


def test_openrouter_moves_to_next_free_model_when_model_id_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    attempted = []

    class FakeResponse:
        def __init__(self, status: int) -> None:
            self.status = status

        def raise_for_status(self) -> None:
            if self.status == 404:
                request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
                response = httpx.Response(404, request=request)
                raise httpx.HTTPStatusError("model not found", request=request, response=response)

        def json(self) -> dict[str, object]:
            return {"choices": [{"message": {"content": "ok"}}], "model": "provider/valid:free"}

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            pass

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            attempted.append(json["model"])
            return FakeResponse(404 if len(attempted) == 1 else 200)

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setenv("OPENROUTER_FALLBACK_MODELS", "provider/valid:free")
    settings = Settings(
        _env_file=None, OPENROUTER_API_KEY="test-key",
        OPENROUTER_MODEL="provider/missing:free",
    )
    result = asyncio.run(OpenRouterClient(settings).chat("hello"))
    assert attempted == ["provider/missing:free", "provider/valid:free"]
    assert result.content == "ok"


def test_openrouter_rejects_insecure_base_url_before_network() -> None:
    settings = Settings(
        _env_file=None,
        OPENROUTER_API_KEY="test-key",
        OPENROUTER_BASE_URL="http://openrouter.ai/api/v1",
    )
    with pytest.raises(OpenRouterError, match="must be an HTTPS URL"):
        asyncio.run(OpenRouterClient(settings).chat("hello"))


def test_openrouter_caps_fallback_chain_to_three_total_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "OPENROUTER_FALLBACK_MODELS",
        "provider/one:free,provider/two:free,provider/three:free,provider/four:free",
    )
    settings = Settings(
        _env_file=None,
        OPENROUTER_API_KEY="test-key",
        OPENROUTER_MODEL="openrouter/free",
    )
    assert OpenRouterClient(settings)._model_chain() == (
        "openrouter/free", "provider/one:free", "provider/two:free"
    )
