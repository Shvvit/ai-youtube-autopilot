import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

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
            request_id="test-request",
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


def make_fetcher() -> WebPageFetcher:
    def handler(request: httpx.Request) -> httpx.Response:
        html = "<html><title>Source</title><body><p>" + TEXT + "</p></body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=html)

    return WebPageFetcher(
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )


def test_fact_checker_validates_quotes_and_requires_two_hosts() -> None:
    report = asyncio.run(FactCheckAgent(FakeLLM(), make_fetcher()).check(make_topic()))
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
                request_id="single-source",
            )

    report = asyncio.run(FactCheckAgent(SingleSourceLLM(), make_fetcher()).check(topic))
    assert report.assessments == ()
    assert report.model == "not-called-insufficient-sources"
    assert any("2 are required" in error for error in report.fetch_errors)


def test_fact_checker_truncates_overlong_explanations_without_changing_evidence() -> None:
    from autopilot.agents.fact_check import _normalize_assessment_payload

    original = "A" * 900
    normalized = _normalize_assessment_payload([{"explanation": original, "claim": "unchanged"}])
    assert normalized[0]["explanation"] == "A" * 697 + "..."
    assert normalized[0]["claim"] == "unchanged"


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


def test_extract_json_accepts_short_preamble() -> None:
    from autopilot.agents.fact_check import _extract_json

    assert _extract_json('Here is the result:\n{"assessments": []}') == '{"assessments": []}'


def test_invalid_model_assessment_has_actionable_diagnostic() -> None:
    class InvalidLLM:
        async def chat(self, prompt: str, *, system: str | None = None):
            return SimpleNamespace(
                content='{"assessments":[{"claim":"x"}]}',
                model="test-free-model",
                request_id="diagnostic-request",
            )

    with pytest.raises(ValueError, match="test-free-model") as exc:
        asyncio.run(FactCheckAgent(InvalidLLM(), make_fetcher()).check(make_topic()))

    assert "diagnostic-request" in str(exc.value)
    assert "ValidationError" in str(exc.value)


def test_google_news_input_urls_are_normalized_to_fetched_publisher_urls() -> None:
    from datetime import UTC, datetime

    from autopilot.providers.web_pages import FetchedPage

    topic = make_topic()
    aliases = (
        "https://news.google.com/rss/articles/first",
        "https://news.google.com/rss/articles/second",
    )
    topic = ResearchedTopic(
        topic.candidate,
        tuple(NewsArticle(f"Article {i}", url, "Google News", None) for i, url in enumerate(aliases)),
        8,
        8,
    )

    class AliasFetcher:
        async def fetch(self, url: str) -> FetchedPage:
            index = aliases.index(url)
            host = ("one", "two")[index]
            return FetchedPage(
                url=url,
                final_url=f"https://{host}.example/story",
                title=f"Publisher {host}",
                text=TEXT,
                fetched_at=datetime.now(UTC),
                status_code=200,
            )

    class AliasLLM:
        async def chat(self, prompt: str, *, system: str | None = None):
            return SimpleNamespace(
                content=json.dumps({
                    "assessments": [{
                        "claim": "The team published a report in 2026.",
                        "status": "supported",
                        "confidence": 0.95,
                        "explanation": "Both independent pages state this.",
                        "citations": [
                            {
                                "source_url": url,
                                "source_title": "Google News",
                                "quote": TEXT.strip(),
                            }
                            for url in aliases
                        ],
                    }]
                }),
                model="test-model",
                request_id="alias-request",
            )

    report = asyncio.run(FactCheckAgent(AliasLLM(), AliasFetcher()).check(topic))
    assessment = report.assessments[0]
    assert assessment.status == "supported"
    assert {item.source_url for item in assessment.citations} == {
        "https://one.example/story",
        "https://two.example/story",
    }

def test_fact_checker_prompt_requires_direct_topic_relevance() -> None:
    class PromptLLM(FakeLLM):
        prompt = ""
        system = ""

        async def chat(self, prompt: str, *, system: str | None = None):
            self.prompt = prompt
            self.system = system or ""
            return await super().chat(prompt, system=system)

    client = PromptLLM()
    asyncio.run(FactCheckAgent(client, make_fetcher()).check(make_topic()))
    assert "Exact topic to verify: Badania naukowe" in client.prompt
    assert "directly cover it" in client.prompt
    assert "unrelated news event" in client.system


def test_www_aliases_are_not_counted_as_independent_publishers():
    from autopilot.agents.fact_check import page_url_host

    assert page_url_host("https://www.example.com/article") == page_url_host(
        "https://example.com/article"
    )
