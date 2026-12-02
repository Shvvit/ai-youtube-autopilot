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



def test_script_agent_recovers_from_markdown_and_invalid_first_response() -> None:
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

    valid = (
        '{"title":"Raport z 2026 roku","hook":"Czy wiesz, co opublikował zespół?",'
        '"narration":"Zespół opublikował raport w 2026 roku. To właśnie tę informację '
        'potwierdzają dwa niezależne źródła. Warto zajrzeć do materiałów i samodzielnie '
        'sprawdzić szczegóły, zanim wyciągniesz własne wnioski.",'
        '"closing":"Sprawdź źródła i oceń sam.","estimated_seconds":35,'
        '"citations":[{"claim":"Zespół opublikował raport w 2026 roku.",'
        '"source_urls":["https://a.example/x","https://b.example/x"]}]}'
    )

    class RetryLLM:
        calls = 0

        async def chat(self, prompt: str, *, system: str | None = None):
            self.calls += 1
            content = "Niepoprawna odpowiedź" if self.calls == 1 else f"Gotowe:\n```json\n{valid}\n```"
            return type("Result", (), {"content": content, "model": "test"})()

    llm = RetryLLM()
    script = asyncio.run(ScriptAgent(llm, max_attempts=2).generate(report))  # type: ignore[arg-type]
    assert script.title == "Raport z 2026 roku"
    assert llm.calls == 2


def test_script_agent_rejects_two_urls_from_the_same_publisher_host() -> None:
    report = FactCheckReport(
        topic="Temat",
        assessments=(
            ClaimAssessment(
                claim="Zespół opublikował raport w 2026 roku.",
                status="supported",
                confidence=0.9,
                explanation="Dwa źródła podają tę informację.",
                citations=[
                    Citation(source_url="https://a.example/one", source_title="A1", quote="Raport opublikowano w 2026 roku."),
                    Citation(source_url="https://a.example/two", source_title="A2", quote="Raport opublikowano w 2026 roku."),
                ],
            ),
        ),
        sources=(),
        fetch_errors=(),
        model="test",
    )

    class FakeLLM:
        async def chat(self, prompt: str, *, system: str | None = None):
            return type("Result", (), {
                "content": (
                    '{"title":"Raport z 2026 roku","hook":"Czy wiesz, co opublikował zespół?",'
                    '"narration":"To jest dłuższa narracja, która opowiada o raporcie i jego '
                    'znaczeniu dla widzów. Warto sprawdzić, co dokładnie ustalili badacze.",'
                    '"closing":"Sprawdź źródła i oceń sam.","estimated_seconds":35,'
                    '"citations":[{"claim":"Zespół opublikował raport w 2026 roku.",'
                    '"source_urls":["https://a.example/one","https://a.example/two"]}]}'
                ),
                "model": "test",
            })()

    with pytest.raises(ValueError, match="independent publisher hosts"):
        asyncio.run(ScriptAgent(FakeLLM()).generate(report))  # type: ignore[arg-type]
