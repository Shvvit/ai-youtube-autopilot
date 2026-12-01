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


def _storyboard(claim):
    return {"title": "Storyboard testowy", "scenes": [
        {"scene_number": i, "narration": excerpt, "duration_seconds": 10,
         "visual_query": "laboratorium naukowe",
         "visual_direction": "Zbliżenie na eksperyment w laboratorium",
         "claim_refs": [claim]}
        for i, excerpt in enumerate([
            "Zaczynamy od ważnego pytania.", "Pierwsza ważna informacja. Druga ważna informacja.",
            "Trzecia ważna informacja. I to jest najważniejszy wniosek."
        ], 1)
    ]}


def _script():
    return SimpleNamespace(
        title="Testowy materiał", estimated_seconds=30,
        hook="Zaczynamy od ważnego pytania.",
        narration="Pierwsza ważna informacja. Druga ważna informacja. Trzecia ważna informacja.",
        closing="I to jest najważniejszy wniosek.",
        citations=[SimpleNamespace(claim="Potwierdzony fakt naukowy.")],
    )


def test_storyboard_requires_verbatim_narration_and_verified_claims():
    data = _storyboard("Potwierdzony fakt naukowy.")
    result = asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
    assert len(result.scenes) == 3


def test_storyboard_rejects_unverified_claim():
    data = _storyboard("Wymyślony fakt bez źródła.")
    with pytest.raises(ValueError, match="outside the verified script"):
        asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
