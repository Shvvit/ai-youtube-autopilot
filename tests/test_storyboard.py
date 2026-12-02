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
        {"scene_number": i, "narration": excerpt, "duration_seconds": 7.5,
         "visual_query": "laboratorium naukowe",
         "visual_direction": "Zbliżenie na eksperyment w laboratorium",
         "claim_refs": [claim]}
        for i, excerpt in enumerate([
            "Zaczynamy od ważnego pytania.", "Pierwsza ważna informacja. Druga ważna informacja.",
            "Trzecia ważna informacja.", "I to jest najważniejszy wniosek."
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
    assert len(result.scenes) == 4


def test_storyboard_rejects_unverified_claim():
    data = _storyboard("Wymyślony fakt bez źródła.")
    with pytest.raises(ValueError, match="outside the verified script"):
        asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))


def test_storyboard_canonicalizes_claim_refs_with_only_case_and_whitespace_changes():
    data = _storyboard("  POTWIERDZONY   FAKT NAUKOWY.  ")
    result = asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
    assert all(
        scene.claim_refs == ["Potwierdzony fakt naukowy."]
        for scene in result.scenes
    )


def test_storyboard_resolves_stable_claim_ids_to_verified_claim_text():
    data = _storyboard("C1")
    result = asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
    assert all(
        scene.claim_refs == ["Potwierdzony fakt naukowy."]
        for scene in result.scenes
    )



def test_storyboard_retries_invalid_markdown_wrapped_response():
    data = _storyboard("Potwierdzony fakt naukowy.")
    valid = json.dumps(data, ensure_ascii=False)

    class RetryClient:
        calls = 0

        async def chat(self, prompt, *, system):
            self.calls += 1
            content = "Niepoprawna odpowiedź" if self.calls == 1 else f"Gotowe:\n```json\n{valid}\n```"
            return SimpleNamespace(content=content)

    client = RetryClient()
    result = asyncio.run(StoryboardAgent(client, max_attempts=2).create(_script()))
    assert len(result.scenes) == 4
    assert client.calls == 2

def test_storyboard_allows_non_factual_scene_without_claim_refs():
    data = _storyboard("Potwierdzony fakt naukowy.")
    data["scenes"][3]["claim_refs"] = []
    result = asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
    assert result.scenes[3].claim_refs == []

def test_storyboard_rejects_missing_refs_on_non_closing_scene():
    data = _storyboard("Potwierdzony fakt naukowy.")
    data["scenes"][1]["claim_refs"] = []
    with pytest.raises(ValueError, match="Only the final scene may omit claim_refs"):
        asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))


def test_storyboard_rejects_reordered_narration_excerpts():
    data = _storyboard("Potwierdzony fakt naukowy.")
    data["scenes"][0]["narration"], data["scenes"][1]["narration"] = (
        data["scenes"][1]["narration"], data["scenes"][0]["narration"]
    )
    with pytest.raises(ValueError, match="original script order"):
        asyncio.run(StoryboardAgent(FakeClient(json.dumps(data))).create(_script()))
