import asyncio
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot.agents.fact_check import FactCheckReport
from autopilot.agents.research import ResearchedTopic
from autopilot.agents.topics import RankedTopic, TopicIdea, TopicScores
from autopilot.orchestrator import AutopilotOrchestrator, NoResearchCandidates
from autopilot.providers.news_rss import NewsArticle


def topic():
    idea = TopicIdea(
        title="Dlaczego niebo jest niebieskie", category="Nauka",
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
        return [topic()]


class FakeResearch:
    def __init__(self, with_articles=True):
        self.with_articles = with_articles

    async def research(self, topics):
        if not self.with_articles:
            return [ResearchedTopic(topics[0], (), 0, topics[0].score)]
        article = NewsArticle("Nauka o świetle", "https://example.org/article",
                              "Example", datetime.now(UTC), "Opis")
        return [ResearchedTopic(topics[0], (article,), 7, 7.8)]


class FakeFactChecker:
    async def check(self, researched):
        return FactCheckReport(researched.candidate.idea.title, (), (), (), "fake-model")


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


def test_orchestrator_pauses_when_research_has_no_sources(tmp_path: Path):
    runner = AutopilotOrchestrator(
        FakeTopics(), FakeResearch(with_articles=False), FakeFactChecker(), FakeProduction()
    )
    with pytest.raises(NoResearchCandidates):
        asyncio.run(runner.run(tmp_path / "job"))
