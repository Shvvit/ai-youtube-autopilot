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
