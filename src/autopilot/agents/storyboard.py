"""Evidence-constrained visual storyboard generation for Shorts."""
from __future__ import annotations

import json
from pydantic import BaseModel, Field, ValidationError

from autopilot.agents.scripts import ShortScript
from autopilot.providers.openrouter import OpenRouterClient


class StoryboardScene(BaseModel):
    scene_number: int = Field(ge=1, le=8)
    narration: str = Field(min_length=8, max_length=500)
    duration_seconds: float = Field(gt=0, le=20)
    visual_query: str = Field(min_length=3, max_length=160)
    visual_direction: str = Field(min_length=8, max_length=300)
    claim_refs: list[str] = Field(min_length=1, max_length=8)


class Storyboard(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    scenes: list[StoryboardScene] = Field(min_length=3, max_length=8)


class StoryboardAgent:
    """Split a verified script into visually distinct scenes without adding facts."""

    def __init__(self, client: OpenRouterClient) -> None:
        self.client = client

    async def create(self, script: ShortScript) -> Storyboard:
        allowed = {citation.claim for citation in script.citations}
        system = (
            "You are a visual storyboard planner for a vertical YouTube Short. "
            "Split the supplied narration into 3–8 sequential scenes. Preserve the wording "
            "and meaning; do not add facts, names, dates, numbers, or claims. Each scene must "
            "contain a contiguous narration excerpt, a concise stock-footage/photo search query, "
            "and a visual direction. claim_refs must exactly match supplied verified claim strings. "
            "Durations should sum to approximately the script's estimated_seconds. Return JSON only "
            "with title and scenes; each scene has scene_number, narration, duration_seconds, "
            "visual_query, visual_direction, claim_refs."
        )
        full_narration = " ".join((script.hook, script.narration, script.closing))
        prompt = (
            f"Estimated duration: {script.estimated_seconds} seconds\n"
            f"Title: {script.title}\nFull narration: {full_narration}\n"
            f"Verified claims: {json.dumps(sorted(allowed), ensure_ascii=False)}"
        )
        result = await self.client.chat(prompt, system=system)
        try:
            storyboard = Storyboard.model_validate(json.loads(result.content.strip()))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError("The model did not return a valid storyboard.") from exc

        scenes = storyboard.scenes
        if [scene.scene_number for scene in scenes] != list(range(1, len(scenes) + 1)):
            raise ValueError("Storyboard scene numbers must be sequential, starting at 1.")
        total = sum(scene.duration_seconds for scene in scenes)
        if abs(total - script.estimated_seconds) > max(5, script.estimated_seconds * 0.2):
            raise ValueError("Storyboard scene durations differ too much from the script duration.")
        source = full_narration.casefold()
        if any(scene.claim_refs and not set(scene.claim_refs).issubset(allowed) for scene in scenes):
            raise ValueError("Storyboard references a claim outside the verified script.")
        if not source or not all(
            " ".join(scene.narration.casefold().split()) in " ".join(source.split())
            for scene in scenes
        ):
            raise ValueError("Every scene narration must be an exact excerpt of the script.")
        return storyboard
