import asyncio
import json
from types import SimpleNamespace

import pytest

from autopilot.agents.storyboard import StoryboardAgent


class FakeClient:
    def __init__(self, content):
        self.content = content

    async def chat(self, prompt, *, system):
        return SimpleNamespace(content=self.content)


def test_storyboard_requires_verbatim_narration_and_verified_claims():
    script = SimpleNamespace(
        title="Testowy materiał",
        narration="Pierwsza ważna informacja. Druga ważna informacja. Trzecia ważna informacja.",
        citations=[SimpleNamespace(claim="Potwierdzony fakt naukowy.")],
    )
    data = {"title": "Storyboard testowy", "scenes": [
        {"index": i, "narration_excerpt": excerpt, "visual_query": "laboratorium naukowe",
         "on_screen_text": f"Fakt {i}", "claim": "Potwierdzony fakt naukowy."}
        for i, excerpt in enumerate([
            "Pierwsza ważna informacja.", "Druga ważna informacja.",
            "Trzecia ważna informacja."
        ], 1)
    ]}
    result = asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).generate(script))
    assert len(result.scenes) == 3


def test_storyboard_rejects_unverified_claim():
    script = SimpleNamespace(
        title="Testowy materiał", narration="To jest fragment narracji. " * 3,
        citations=[SimpleNamespace(claim="Znany i potwierdzony fakt.")],
    )
    data = {"title": "Storyboard", "scenes": [
        {"index": i, "narration_excerpt": "To jest fragment narracji.",
         "visual_query": "neutralne zdjęcie", "on_screen_text": "Informacja",
         "claim": "Wymyślony fakt bez źródła."} for i in range(1, 4)
    ]}
    with pytest.raises(ValueError, match="outside the verified script"):
        asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).generate(script))
