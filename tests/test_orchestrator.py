import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot.agents.fact_check import Citation, ClaimAssessment, FactCheckReport
from autopilot.agents.research import ResearchedTopic
from autopilot.agents.topics import RankedTopic, TopicIdea, TopicScores
from autopilot.orchestrator import AutopilotOrchestrator, NoResearchCandidates, NoVerifiedClaims
from autopilot.providers.news_rss import NewsArticle
from autopilot.providers.openrouter import OpenRouterError


def topic(title="Dlaczego niebo jest niebieskie"):
    idea = TopicIdea(
        title=title, category="Nauka",
        hook="Czy zastanawiałeś się, dlaczego niebo jest niebieskie?",
        concept="Krótkie wyjaśnienie rozpraszania światła w atmosferze.",
        audience_fit="Dla osób ciekawych prostych zjawisk naukowych.",
        scores=TopicScores(audience_interest=8, retention_potential=8, originality=7,
                           fact_checkability=9, production_feasibility=9),
        scoring_rationale="Temat jest łatwy do sprawdzenia i wizualizacji.",
    )
    return RankedTopic(idea, 8.2)


class FakeTopics:
    async def generate(self, *, count, language):
        return [topic(), topic("Dlaczego oceany są słone")]


class FakeResearch:
    def __init__(self, with_articles=True):
        self.with_articles = with_articles

    async def research(self, topics, *, language="pl", country="PL"):
        self.language = language
        self.country = country
        if not self.with_articles:
            return [ResearchedTopic(topics[0], (), 0, topics[0].score)]
        results = []
        for index, candidate in enumerate(topics):
            article = NewsArticle(
                f"Materiał {index}", f"https://example{index}.org/article",
                f"Example {index}", datetime.now(UTC), "Opis",
            )
            results.append(ResearchedTopic(candidate, (article,), 7, 7.8))
        return results


def supported_report(researched):
    assessment = ClaimAssessment(
        claim="To jest potwierdzona informacja.",
        status="supported",
        confidence=0.9,
        explanation="Dwa niezależne źródła potwierdzają tę informację.",
        citations=[
            Citation(source_url="https://one.example/a", source_title="One", quote="Dokładny cytat ze źródła numer jeden."),
            Citation(source_url="https://two.example/b", source_title="Two", quote="Dokładny cytat ze źródła numer dwa."),
        ],
    )
    return FactCheckReport(researched.candidate.idea.title, (assessment,), (), (), "fake-model")


class FakeFactChecker:
    async def check(self, researched):
        return supported_report(researched)


class RetryFactChecker:
    def __init__(self):
        self.calls = 0

    async def check(self, researched):
        self.calls += 1
        if self.calls == 1:
            return FactCheckReport(researched.candidate.idea.title, (), (), ("No readable pages",), "fake-model")
        return supported_report(researched)


class FakeProduction:
    async def produce(self, report, output_dir, *, language):
        output_dir.mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(
            render=SimpleNamespace(video_path=output_dir / "short.mp4",
                                   manifest_path=output_dir / "manifest.json"),
            quality=SimpleNamespace(passed=True),
            script=SimpleNamespace(title="Testowy Short"),
        )


def test_orchestrator_runs_to_quality_checked_video_metadata(tmp_path: Path):
    runner = AutopilotOrchestrator(FakeTopics(), FakeResearch(), FakeFactChecker(), FakeProduction())
    result = asyncio.run(runner.run(tmp_path / "job"))
    assert result["quality_passed"] is True
    assert result["topic"] == "Dlaczego niebo jest niebieskie"
    assert (tmp_path / "job" / "topics.json").is_file()
    assert (tmp_path / "job" / "research.json").is_file()
    assert (tmp_path / "job" / "fact-check.json").is_file()
    assert (tmp_path / "job" / "fact-check-attempts.json").is_file()


def test_orchestrator_tries_next_topic_if_first_has_no_verified_claims(tmp_path: Path):
    checker = RetryFactChecker()
    runner = AutopilotOrchestrator(
        FakeTopics(), FakeResearch(), checker, FakeProduction(),
        max_fact_check_candidates=2,
    )
    result = asyncio.run(runner.run(tmp_path / "job"))
    assert checker.calls == 2
    assert result["topic"] == "Dlaczego oceany są słone"
    assert len(json.loads((tmp_path / "job" / "fact-check-attempts.json").read_text())) == 2


def test_orchestrator_pauses_when_research_has_no_sources(tmp_path: Path):
    runner = AutopilotOrchestrator(
        FakeTopics(), FakeResearch(with_articles=False), FakeFactChecker(), FakeProduction()
    )
    with pytest.raises(NoResearchCandidates):
        asyncio.run(runner.run(tmp_path / "job"))


def test_orchestrator_pauses_after_all_unverified_candidates(tmp_path: Path):
    class NoEvidence:
        async def check(self, researched):
            return FactCheckReport(researched.candidate.idea.title, (), (), ("No readable pages",), "fake-model")

    runner = AutopilotOrchestrator(FakeTopics(), FakeResearch(), NoEvidence(), FakeProduction())
    with pytest.raises(NoVerifiedClaims):
        asyncio.run(runner.run(tmp_path / "job"))
    assert (tmp_path / "job" / "fact-check-attempts.json").is_file()



def test_orchestrator_continues_after_transient_model_failure(tmp_path: Path):
    class FlakyFactChecker:
        def __init__(self):
            self.calls = 0

        async def check(self, researched):
            self.calls += 1
            if self.calls == 1:
                raise OpenRouterError("OpenRouter returned an empty response.")
            return supported_report(researched)

    checker = FlakyFactChecker()
    runner = AutopilotOrchestrator(
        FakeTopics(), FakeResearch(), checker, FakeProduction(),
        max_fact_check_candidates=2,
    )
    result = asyncio.run(runner.run(tmp_path / "job"))

    assert checker.calls == 2
    assert result["topic"] == "Dlaczego oceany są słone"
    attempts = json.loads((tmp_path / "job" / "fact-check-attempts.json").read_text())
    assert attempts[0]["error"].startswith("OpenRouterError:")
    assert attempts[1]["verified"] is True


def test_orchestrator_uses_english_research_for_english_shorts(tmp_path: Path):
    research = FakeResearch()
    runner = AutopilotOrchestrator(
        FakeTopics(), research, FakeFactChecker(), FakeProduction()
    )
    asyncio.run(runner.run(tmp_path / "english-job", language="English"))

    assert research.language == "en"
    assert research.country == "US"
