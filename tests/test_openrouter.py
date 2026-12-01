import asyncio

import pytest

from autopilot.config import Settings
from autopilot.providers.openrouter import OpenRouterClient, OpenRouterNotConfigured


def test_openrouter_requires_key_before_network_call() -> None:
    client = OpenRouterClient(Settings(_env_file=None, OPENROUTER_API_KEY=None))
    with pytest.raises(OpenRouterNotConfigured):
        asyncio.run(client.chat("Create a short test response"))
