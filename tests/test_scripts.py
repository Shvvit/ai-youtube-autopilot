import asyncio

import pytest

from autopilot.agents.fact_check import ClaimAssessment, Citation, FactCheckReport
from autopilot.agents.scripts import InsufficientVerifiedClaims, ScriptAgent


def test_script_agent_blocks_when_no_claims_are_supported() -> None:
    report = FactCheckReport(
        topic="Temat",
        assessments=(
            ClaimAssessment(
                claim="To jest przykładowe twierdzenie.",
                status="insufficient_evidence",
                confidence=0.2,
                explanation="Brak niezależnego potwierdzenia.",
                citations=[],
            ),
        ),
        sources=(),
        fetch_errors=(),
        model="test",
    )

    class NeverCalled:
        async def chat(self, prompt: str, *, system: str | None = None):
            raise AssertionError("LLM must not be called without supported claims.")

    with pytest.raises(InsufficientVerifiedClaims):
        asyncio.run(ScriptAgent(NeverCalled()).generate(report))  # type: ignore[arg-type]


def test_script_agent_rejects_unverified_claim_or_source() -> None:
    report = FactCheckReport(
        topic="Temat",
        assessments=(
            ClaimAssessment(
                claim="Zespół opublikował raport w 2026 roku.",
                status="supported",
                confidence=0.9,
                explanation="Dwa źródła podają tę informację.",
                citations=[
                    Citation(source_url="https://a.example/x", source_title="A", quote="Raport opublikowano w 2026 roku."),
                    Citation(source_url="https://b.example/x", source_title="B", quote="Raport opublikowano w 2026 roku."),
                ],
            ),
        ),
        sources=(),
        fetch_errors=(),
        model="test",
    )

    class BadLLM:
        async def chat(self, prompt: str, *, system: str | None = None):
            return type("Result", (), {
                "content": (
                    '{"title":"Testowy film","hook":"Czy wiesz, co wydarzyło się w 2026 roku?",'
                    '"narration":"To jest dłuższa narracja, która opowiada o raporcie i jego '
                    'znaczeniu dla widzów. Warto sprawdzić, co dokładnie ustalili badacze.",'
                    '"closing":"Sprawdź źródła i oceń sam.","estimated_seconds":35,'
                    '"citations":[{"claim":"Wymyślona informacja.","source_urls":'
                    '["https://a.example/x","https://b.example/x"]}]}'
                ),
                "model": "test",
            })()

    with pytest.raises(ValueError, match="outside the verified evidence"):
        asyncio.run(ScriptAgent(BadLLM()).generate(report))  # type: ignore[arg-type]
