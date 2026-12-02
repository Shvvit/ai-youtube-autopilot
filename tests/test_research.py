import asyncio
from datetime import UTC, datetime

from autopilot.agents.research import ResearchAgent, _evidence_score
from autopilot.agents.topics import RankedTopic, TopicIdea, TopicScores
from autopilot.providers.news_rss import NewsArticle


def topic(title: str, score: float = 8.0) -> RankedTopic:
    idea = TopicIdea(
        title=title,
        category="Nauka",
        hook="Czy wiesz, dlaczego to działa?",
        concept="Krótkie wyjaśnienie zjawiska na prostym przykładzie.",
        audience_fit="Osoby ciekawe świata i prostych wyjaśnień.",
        scores=TopicScores(
            audience_interest=8,
            retention_potential=8,
            originality=8,
            fact_checkability=8,
            production_feasibility=8,
        ),
        scoring_rationale="Temat ma jasny zakres i można go dobrze wyjaśnić.",
    )
    return RankedTopic(idea=idea, score=score)


class FakeProvider:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, **kwargs: object) -> list[NewsArticle]:
        self.queries.append(query)
        return [
            NewsArticle(
                title=f"Materiał: {query}",
                url=f"https://source{i}.example/article",
                source=f"Source {i}",
                published_at=datetime(2026, 12, 1, tzinfo=UTC),
            )
            for i in range(3)
        ]


def test_research_searches_each_topic_and_ranks_results() -> None:
    provider = FakeProvider()
    agent = ResearchAgent(provider)  # type: ignore[arg-type]
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)

    results = asyncio.run(agent.research([topic("Temat A"), topic("Temat B", 9)], now=now))

    assert len(provider.queries) == 2
    assert {item.candidate.idea.title for item in results} == {"Temat A", "Temat B"}
    assert results[0].candidate.idea.title == "Temat B"
    assert len(results[0].articles) == 3
    assert results[0].evidence_score > 0


def test_no_sources_means_zero_evidence_score() -> None:
    assert _evidence_score([], datetime.now(UTC)) == 0



class PartiallyFailingProvider(FakeProvider):
    async def search(self, query: str, **kwargs: object) -> list[NewsArticle]:
        from autopilot.providers.news_rss import NewsSearchError

        if query == "Temat A":
            raise NewsSearchError("Google News RSS returned HTTP 429.")
        return await super().search(query, **kwargs)


def test_one_rss_failure_does_not_cancel_other_topic_research() -> None:
    provider = PartiallyFailingProvider()
    agent = ResearchAgent(provider)  # type: ignore[arg-type]

    results = asyncio.run(
        agent.research([topic("Temat A"), topic("Temat B")])
    )
    by_title = {item.candidate.idea.title: item for item in results}

    assert by_title["Temat A"].articles == ()
    assert "HTTP 429" in (by_title["Temat A"].search_error or "")
    assert len(by_title["Temat B"].articles) == 3
    assert by_title["Temat B"].search_error is None
