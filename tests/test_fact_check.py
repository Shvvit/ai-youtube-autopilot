import asyncio
import json
from types import SimpleNamespace

import httpx

from autopilot.agents.fact_check import FactCheckAgent
from autopilot.agents.research import ResearchedTopic
from autopilot.agents.topics import RankedTopic, TopicIdea, TopicScores
from autopilot.providers.news_rss import NewsArticle
from autopilot.providers.web_pages import WebPageFetcher


TEXT = "The research team published a report in 2026. " * 8


class FakeLLM:
    async def chat(self, prompt: str, *, system: str | None = None):
        return SimpleNamespace(
            content=json.dumps(
                {
                    "assessments": [
                        {
                            "claim": "The team published a report in 2026.",
                            "status": "supported",
                            "confidence": 0.95,
                            "explanation": "The page states this.",
                            "citations": [
                                {
                                    "source_url": f"https://{host}.example/story",
                                    "source_title": host.title(),
                                    "quote": TEXT.strip(),
                                }
                                for host in ("one", "two")
                            ]
                            + [
                                {
                                    "source_url": "https://fake.example/story",
                                    "source_title": "Fake",
                                    "quote": "Fabricated supporting quote not present.",
                                }
                            ],
                        }
                    ]
                }
            ),
            model="test-model",
        )


def make_topic() -> ResearchedTopic:
    idea = TopicIdea(
        title="Badania naukowe",
        category="Nauka",
        hook="Co odkryli naukowcy w nowym raporcie?",
        concept="Wyjaśnienie najważniejszych wyników i ich znaczenia.",
        audience_fit="Osoby zainteresowane nauką i technologią.",
        scores=TopicScores(
            audience_interest=8, retention_potential=8, originality=8,
            fact_checkability=9, production_feasibility=8,
        ),
        scoring_rationale="Temat ma źródła i można go zweryfikować.",
    )
    ranked = RankedTopic(idea=idea, score=8.2)
    articles = tuple(
        NewsArticle(f"Article {i}", f"https://{host}.example/story", host, None)
        for i, host in enumerate(("one", "two"))
    )
    return ResearchedTopic(ranked, articles, 8, 8)


def test_fact_checker_validates_quotes_and_requires_two_hosts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        html = "<html><title>Source</title><body><p>" + TEXT + "</p></body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=html)

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )
    report = asyncio.run(FactCheckAgent(FakeLLM(), fetcher).check(make_topic()))
    assert len(report.sources) == 2
    assert len(report.assessments) == 1
    assessment = report.assessments[0]
    assert assessment.status == "supported"
    assert len(assessment.citations) == 2


def test_one_source_never_becomes_supported() -> None:
    topic = make_topic()
    topic = ResearchedTopic(topic.candidate, topic.articles[:1], 5, 6)

    class SingleSourceLLM:
        async def chat(self, prompt: str, *, system: str | None = None):
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "assessments": [
                            {
                                "claim": "The team published a report in 2026.",
                                "status": "supported",
                                "confidence": 0.9,
                                "explanation": "It says so.",
                                "citations": [
                                    {
                                        "source_url": "https://one.example/story",
                                        "source_title": "One",
                                        "quote": TEXT.strip(),
                                    }
                                ],
                            }
                        ]
                    }
                ),
                model="test-model",
            )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><title>Source</title><body><p>" + TEXT + "</p></body></html>",
        )

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )
    report = asyncio.run(FactCheckAgent(SingleSourceLLM(), fetcher).check(topic))
    assert report.assessments[0].status == "insufficient_evidence"
    assert len(report.assessments[0].citations) == 1



def test_evidence_excerpt_is_bounded_and_keeps_complete_words() -> None:
    from autopilot.agents.fact_check import _evidence_excerpt

    excerpt = _evidence_excerpt("word " * 3000, limit=100)
    assert len(excerpt) <= 100
    assert not excerpt.endswith(" ")


def test_fact_check_report_records_rejected_citations() -> None:
    from autopilot.agents.fact_check import FactCheckReport

    report = FactCheckReport(
        topic="Test topic",
        assessments=(),
        sources=(),
        fetch_errors=(),
        model="test-model",
        citation_rejections=("claim_1: quotation did not match",),
    )
    assert len(report.citation_rejections) == 1
