import asyncio

import pytest
from typing import Self

from autopilot.config import Settings
from autopilot.providers.openrouter import OpenRouterClient, OpenRouterNotConfigured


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



def test_openrouter_retries_rate_limit_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    calls = 0
    waits: list[float] = []

    class FakeResponse:
        def __init__(self, limited: bool) -> None:
            self.limited = limited
            self.status_code = 429
            self.headers = {"Retry-After": "3"}

        def raise_for_status(self) -> None:
            if self.limited:
                request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
                response = httpx.Response(429, request=request, headers=self.headers)
                raise httpx.HTTPStatusError("rate limited", request=request, response=response)

        def json(self) -> dict[str, object]:
            return {"choices": [{"message": {"content": "recovered"}}], "model": "test-model"}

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
            return FakeResponse(limited=calls == 1)

    async def record_wait(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("autopilot.providers.openrouter.asyncio.sleep", record_wait)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="test-key")
    result = asyncio.run(OpenRouterClient(settings, max_attempts=2).chat("hello"))

    assert calls == 2
    assert waits == [3.0]
    assert result.content == "recovered"


def test_openrouter_falls_back_to_next_free_model_after_429(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    seen_models: list[str] = []

    class FakeResponse:
        def __init__(self, limited: bool, model: str) -> None:
            self.limited = limited
            self.model = model

        def raise_for_status(self) -> None:
            if self.limited:
                request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
                response = httpx.Response(429, request=request)
                raise httpx.HTTPStatusError("rate limited", request=request, response=response)

        def json(self) -> dict[str, object]:
            return {
                "choices": [{"message": {"content": "fallback worked"}}],
                "model": self.model,
            }

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            model = str(json["model"])
            seen_models.append(model)
            return FakeResponse(
                limited=model == "openrouter/free",
                model=model,
            )

    async def no_wait(seconds: float) -> None:
        return None

    monkeypatch.setattr("autopilot.providers.openrouter.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("autopilot.providers.openrouter.asyncio.sleep", no_wait)
    settings = Settings(_env_file=None, OPENROUTER_API_KEY="test-key")
    result = asyncio.run(OpenRouterClient(settings, max_attempts=1).chat("hello"))

    assert seen_models == [
        "openrouter/free",
        "baidu/ernie-5.5-flash-preview:free",
    ]
    assert result.content == "fallback worked"
    assert result.model == "baidu/ernie-5.5-flash-preview:free"
