"""Short-form script drafting constrained to fact-checked claims."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field, ValidationError

from autopilot.agents.fact_check import FactCheckReport, page_url_host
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
    """Extract the first complete JSON object, including from prose or fenced output."""
    cleaned = value.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        lines = lines[1:] if lines and lines[0].startswith("```") else lines
        lines = lines[:-1] if lines and lines[-1].strip() == "```" else lines
        cleaned = "\n".join(lines).strip()

    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character != "{":
            continue
        try:
            _, end = decoder.raw_decode(cleaned[index:])
        except json.JSONDecodeError:
            continue
        return cleaned[index : index + end]
    raise ValueError("No complete JSON object found in model response.")


class ScriptAgent:
    """Create a 30–60 second Polish Short using only supported, cited claims."""

    def __init__(self, client: OpenRouterClient, *, max_attempts: int = 1) -> None:
        if not 1 <= max_attempts <= 4:
            raise ValueError("max_attempts must be between 1 and 4")
        self.client = client
        self.max_attempts = max_attempts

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
            "supported claims; do not add outside facts, numbers, dates, names, procedures, "
            "safety assurances, or causal claims. Every factual statement in the title, hook, "
            "narration, and closing must be directly entailed by at least one supplied supported "
            "claim. Do not turn a general data-breach source into instructions for checking a "
            "password, account, or service unless that exact procedure is supported. If the "
            "evidence does not support the proposed topic or its central promise, say so by "
            "returning no script rather than filling gaps with assumptions. "
            "Keep the hook honest, narration natural, and target 30–60 seconds. Return exactly "
            "one JSON object, with no markdown or surrounding prose, matching this shape: "
            '{"title":"...","hook":"...","narration":"...","closing":"...",'
            '"estimated_seconds":40,"citations":[{"claim":"EXACT supplied claim",'
            '"source_urls":["https://source-one","https://source-two"]}]}. '
            "Use 30–60 for estimated_seconds, 100–1800 characters for narration, "
            "and include at least one citation. Each citation must repeat an exact supplied "
            "claim and list at least two supplied URLs supporting it. All viewer-facing text "
            "must use the requested language."
        )
        base_prompt = (
            f"Write one original Short in {language} about: {report.topic}\n"
            f"Verified evidence only:\n{json.dumps(evidence, ensure_ascii=False)}"
        )

        last_error = "Unknown script validation error."
        for attempt in range(1, self.max_attempts + 1):
            prompt = base_prompt
            if attempt > 1:
                prompt += (
                    "\n\nYour previous response was invalid: "
                    f"{last_error}. Correct the format and return a complete valid JSON object. "
                    "Do not change or invent any verified claim or source URL."
                )
            result = await self.client.chat(prompt, system=system)
            try:
                script = ShortScript.model_validate(json.loads(_extract_json(result.content)))
                for citation in script.citations:
                    permitted = allowed_claims.get(citation.claim)
                    if permitted is None or not set(citation.source_urls).issubset(permitted):
                        raise ValueError(
                            "A citation used a claim or source outside the verified evidence."
                        )
                    source_hosts = {
                        page_url_host(url) for url in citation.source_urls if page_url_host(url)
                    }
                    if len(source_hosts) < 2:
                        raise ValueError(
                            "Every scripted factual claim needs two independent publisher hosts."
                        )
                return script
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = str(exc)[:1200]

        raise ValueError(
            f"The model did not return a valid Shorts script after {self.max_attempts} "
            f"attempts. Last validation error: {last_error}"
        )
