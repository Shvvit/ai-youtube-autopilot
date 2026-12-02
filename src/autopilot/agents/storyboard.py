"""Evidence-constrained visual storyboard generation for Shorts."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field, ValidationError

from autopilot.agents.scripts import ShortScript, _extract_json
from autopilot.providers.openrouter import OpenRouterClient


class StoryboardScene(BaseModel):
    scene_number: int = Field(ge=1, le=8)
    narration: str = Field(min_length=8, max_length=500)
    duration_seconds: float = Field(gt=0, le=20)
    visual_query: str = Field(min_length=3, max_length=160)
    visual_direction: str = Field(min_length=8, max_length=300)
    claim_refs: list[str] = Field(default_factory=list, max_length=8)


class Storyboard(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    scenes: list[StoryboardScene] = Field(min_length=3, max_length=8)


class StoryboardAgent:
    """Split a verified script into visually distinct scenes without adding facts."""

    @staticmethod
    def _claim_key(value: str) -> str:
        """Normalize harmless model formatting differences without accepting paraphrases."""
        return " ".join(value.casefold().split())

    def __init__(self, client: OpenRouterClient, *, max_attempts: int = 1) -> None:
        if not 1 <= max_attempts <= 4:
            raise ValueError("max_attempts must be between 1 and 4")
        self.client = client
        self.max_attempts = max_attempts

    async def create(self, script: ShortScript) -> Storyboard:
        verified_claims = list(dict.fromkeys(citation.claim for citation in script.citations))
        allowed = {self._claim_key(claim): claim for claim in verified_claims}
        claim_ids = {
            f"C{index}": claim for index, claim in enumerate(verified_claims, start=1)
        }
        system = (
            "You are a visual storyboard planner for a vertical YouTube Short. "
            "Split the supplied narration into 3–8 sequential scenes. Preserve the wording "
            "and meaning; do not add facts, names, dates, numbers, or claims. Each scene must "
            "contain a contiguous narration excerpt, a concise stock-footage/photo search query, "
            "and a visual direction. Every scene except the final non-factual closing "
            "call-to-action must include at least one claim_refs ID from the supplied "
            "verified-claims list. Only that final closing scene may use an empty list. "
            "Never invent a claim just to fill the list. "
            "Durations should sum to approximately the script's estimated_seconds. Return exactly "
            "one JSON object, without markdown or surrounding prose, in this shape: "
            '{"title":"...","scenes":[{"scene_number":1,"narration":"exact excerpt",'
            '"duration_seconds":10,"visual_query":"...","visual_direction":"...",'
            '"claim_refs":["C1"]}]}. Use 3–8 scenes, sequential numbers, '
            "and durations totalling approximately the requested length. For claim_refs, "
            "use only short reference IDs (such as C1) shown beside the verified claims. "
            "Never write claim text, paraphrase claims, or invent an ID."
        )
        full_narration = f"{script.hook} {script.narration} {script.closing}"
        claim_payload = json.dumps(
            [{"id": key, "claim": value} for key, value in claim_ids.items()],
            ensure_ascii=False,
        )
        base_prompt = (
            f"Estimated duration: {script.estimated_seconds} seconds\n"
            f"Title: {script.title}\nFull narration: {full_narration}\n"
            f"Verified claims (use these IDs in claim_refs): {claim_payload}"
        )

        last_error = "Unknown storyboard validation error."
        for attempt in range(1, self.max_attempts + 1):
            prompt = base_prompt
            if attempt > 1:
                prompt += (
                    "\n\nYour previous response was invalid: "
                    f"{last_error}. Return a complete corrected JSON object. "
                    "Keep all narration as exact excerpts. Use only claim reference IDs from "
                    "the Verified claims list (for example C1). Do not write claim text "
                    "or invent reference IDs."
                )
            result = await self.client.chat(prompt, system=system)
            try:
                storyboard = Storyboard.model_validate(json.loads(_extract_json(result.content)))
                scenes = storyboard.scenes
                if [scene.scene_number for scene in scenes] != list(range(1, len(scenes) + 1)):
                    raise ValueError("Storyboard scene numbers must be sequential, starting at 1.")
                total = sum(scene.duration_seconds for scene in scenes)
                if abs(total - script.estimated_seconds) > max(5, script.estimated_seconds * 0.2):
                    raise ValueError(
                        "Storyboard scene durations differ too much from the script duration."
                    )
                source = " ".join(full_narration.casefold().split())
                # Free models sometimes alter whitespace or capitalization while copying
                # a claim. Canonicalize only those harmless differences; never accept a
                # paraphrase or a claim that is not in the verified script.
                for scene in scenes:
                    canonical_refs: list[str] = []
                    for claim_ref in scene.claim_refs:
                        canonical = claim_ids.get(claim_ref) or allowed.get(
                            self._claim_key(claim_ref)
                        )
                        if canonical is None:
                            raise ValueError(
                                "Storyboard references a claim outside the verified script."
                            )
                        if canonical not in canonical_refs:
                            canonical_refs.append(canonical)
                    scene.claim_refs = canonical_refs
                normalized_closing = " ".join(script.closing.casefold().split())
                for scene_index, scene in enumerate(scenes):
                    if not scene.claim_refs:
                        normalized_scene = " ".join(scene.narration.casefold().split())
                        if scene_index != len(scenes) - 1 or normalized_scene != normalized_closing:
                            raise ValueError(
                                "Only the final scene may omit claim_refs, and it must be "
                                "the exact non-factual closing call-to-action."
                            )
                cursor = 0
                for scene in scenes:
                    excerpt = " ".join(scene.narration.casefold().split())
                    position = source.find(excerpt, cursor)
                    if not excerpt or position < 0:
                        raise ValueError(
                            "Scene narration must be an exact, non-overlapping excerpt "
                            "in the original script order."
                        )
                    cursor = position + len(excerpt)
                return storyboard
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = str(exc)[:1200]

        raise ValueError(
            f"The model did not return a valid storyboard after {self.max_attempts} "
            f"attempts. Last validation error: {last_error}"
        )
