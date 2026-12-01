"""Short-form script drafting constrained to fact-checked claims."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field, ValidationError

from autopilot.agents.fact_check import FactCheckReport
from autopilot.providers.openrouter import OpenRouterClient


class ScriptCitation(BaseModel):
    claim: str = Field(min_length=8, max_length=500)
    source_urls: list[str] = Field(min_length=2, max_length=6)


class ShortScript(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    hook: str = Field(min_length=10, max_length=180)
    narration: str = Field(min_length=100, max_length=1800)
    closing: str = Field(min_length=8, max_length=180)
    estimated_seconds: int = Field(ge=30, le=60)
    citations: list[ScriptCitation] = Field(min_length=1, max_length=8)


class InsufficientVerifiedClaims(RuntimeError):
    """Script generation is blocked until enough claims have verified citations."""


def _extract_json(value: str) -> str:
    cleaned = value.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:] if lines and lines[0].startswith("```") else lines
        lines = lines[:-1] if lines and lines[-1].strip() == "```" else lines
        cleaned = "\n".join(lines).strip()
    return cleaned


class ScriptAgent:
    """Create a 30–60 second Polish Short using only supported, cited claims."""

    def __init__(self, client: OpenRouterClient) -> None:
        self.client = client

    async def generate(self, report: FactCheckReport, *, language: str = "Polish") -> ShortScript:
        supported = [item for item in report.assessments if item.status == "supported"]
        if not supported:
            raise InsufficientVerifiedClaims(
                "No supported claims with validated citations; script generation is paused."
            )

        evidence = []
        allowed_claims: dict[str, set[str]] = {}
        for item in supported:
            urls = sorted({citation.source_url for citation in item.citations})
            if len(urls) < 2:
                continue
            allowed_claims[item.claim] = set(urls)
            evidence.append(
                {
                    "claim": item.claim,
                    "explanation": item.explanation,
                    "citations": [
                        {"url": citation.source_url, "quote": citation.quote}
                        for citation in item.citations
                    ],
                }
            )
        if not evidence:
            raise InsufficientVerifiedClaims(
                "Supported claims do not have two independent validated sources."
            )

        system = (
            "You write accurate, engaging YouTube Shorts scripts. Use only the supplied "
            "supported claims; do not add outside facts, numbers, dates, names, or causal claims. "
            "Keep the hook honest, narration natural, and target 30–60 seconds. Return only JSON "
            "matching title, hook, narration, closing, estimated_seconds, citations. Each citations "
            "entry must repeat an exact supplied claim and list at least two source URLs supporting it. "
            "All viewer-facing text must use the requested language."
        )
        prompt = (
            f"Write one original Short in {language} about: {report.topic}\n"
            f"Verified evidence only:\n{json.dumps(evidence, ensure_ascii=False)}"
        )
        result = await self.client.chat(prompt, system=system)
        try:
            script = ShortScript.model_validate(json.loads(_extract_json(result.content)))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError("The model did not return a valid Shorts script.") from exc

        for citation in script.citations:
            permitted = allowed_claims.get(citation.claim)
            if permitted is None or not set(citation.source_urls).issubset(permitted):
                raise ValueError("Script cited a claim or source outside the verified evidence.")
            if len(set(citation.source_urls)) < 2:
                raise ValueError("Every scripted factual claim needs two independent sources.")
        return script
