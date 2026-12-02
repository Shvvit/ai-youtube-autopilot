"""Topic ideation agent and deterministic candidate scoring."""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from autopilot.providers.openrouter import OpenRouterClient


class TopicScores(BaseModel):
    """Model-estimated topic scores on a 0–10 scale; research must verify them."""

    audience_interest: int = Field(ge=0, le=10)
    retention_potential: int = Field(ge=0, le=10)
    originality: int = Field(ge=0, le=10)
    fact_checkability: int = Field(ge=0, le=10)
    production_feasibility: int = Field(ge=0, le=10)


class TopicIdea(BaseModel):
    """A proposed Short topic, not yet researched or approved."""

    title: str = Field(min_length=5, max_length=100)
    category: str = Field(min_length=2, max_length=40)
    hook: str = Field(min_length=10, max_length=220)
    concept: str = Field(min_length=20, max_length=700)
    audience_fit: str = Field(min_length=10, max_length=300)
    scores: TopicScores
    scoring_rationale: str = Field(min_length=10, max_length=500)


@dataclass(frozen=True)
class RankedTopic:
    idea: TopicIdea
    score: float


def score_topic(idea: TopicIdea) -> float:
    """Return a deterministic weighted score from 0 to 10."""
    scores = idea.scores
    weighted = (
        scores.audience_interest * 0.25
        + scores.retention_potential * 0.25
        + scores.originality * 0.20
        + scores.fact_checkability * 0.15
        + scores.production_feasibility * 0.15
    )
    return round(weighted, 2)


def rank_topics(ideas: list[TopicIdea]) -> list[RankedTopic]:
    """Rank candidates by weighted score, highest first."""
    ranked = [RankedTopic(idea=idea, score=score_topic(idea)) for idea in ideas]
    return sorted(ranked, key=lambda item: item.score, reverse=True)


def _extract_json(text: str) -> str:
    """Extract the first complete JSON array, even if the model adds prose or fences."""
    cleaned = text.strip()
    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character != "[":
            continue
        try:
            value, end = decoder.raw_decode(cleaned[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, list):
            return cleaned[index : index + end]
    raise ValueError("No complete JSON array found in model response.")


class TopicIdeaAgent:
    """Generate topic candidates; a separate research stage must verify claims."""

    def __init__(self, client: OpenRouterClient, *, max_attempts: int = 3) -> None:
        if not 1 <= max_attempts <= 4:
            raise ValueError("max_attempts must be between 1 and 4")
        self.client = client
        self.max_attempts = max_attempts

    async def generate(self, *, count: int = 8, language: str = "Polish") -> list[RankedTopic]:
        if not 1 <= count <= 20:
            raise ValueError("count must be between 1 and 20")

        system = (
            "You are an editorial ideation agent for an original YouTube Shorts channel. "
            "Generate diverse, genuinely useful ideas, not copied formats or recycled listicles. "
            "Do not claim that a topic is currently trending unless live research was provided. "
            "Scores are hypotheses, not verified audience data. Avoid misinformation, dangerous "
            "instructions, and sensational claims. Return only a valid JSON array matching the "
            "requested fields. All viewer-facing text must use the requested language."
        )
        prompt = f"""
Generate exactly {count} distinct YouTube Shorts topic candidates in {language}.

Return a JSON array. Every item must contain:
- title: concise working title
- category: broad subject category
- hook: opening line that earns attention without misleading the viewer
- concept: what the 25–45 second Short explains or demonstrates
- audience_fit: who may find it useful or interesting
- scores: five integer estimates from 0 to 10:
  audience_interest, retention_potential, originality,
  fact_checkability, production_feasibility
- scoring_rationale: short explanation of the estimates

Do not invent sources, statistics, quotes, or claims of current popularity.
"""
        last_error = "Unknown topic response validation error."
        for attempt in range(1, self.max_attempts + 1):
            attempt_prompt = prompt
            if attempt > 1:
                attempt_prompt += (
                    "\n\nYour previous response was invalid: "
                    f"{last_error}. Return a corrected complete JSON array only. "
                    "Do not add markdown, comments, or surrounding prose."
                )
            result = await self.client.chat(attempt_prompt, system=system)
            try:
                payload = json.loads(_extract_json(result.content))
                ideas = TypeAdapter(list[TopicIdea]).validate_python(payload)
                if len(ideas) != count:
                    raise ValueError(f"Expected {count} topic ideas, received {len(ideas)}.")
                return rank_topics(ideas)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = str(exc)[:1200]

        raise ValueError(
            f"The model did not return a valid topic candidate JSON array "
            f"after {self.max_attempts} attempts. Last validation error: {last_error}"
        )
