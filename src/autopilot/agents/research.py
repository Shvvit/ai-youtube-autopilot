"""Evidence gathering and ranking for shortlisted YouTube Shorts topics."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlparse

from autopilot.agents.topics import RankedTopic
from autopilot.providers.news_rss import GoogleNewsRSSProvider, NewsArticle, NewsSearchError


@dataclass(frozen=True)
class ResearchedTopic:
    candidate: RankedTopic
    articles: tuple[NewsArticle, ...]
    evidence_score: float
    final_score: float
    search_error: str | None = None


class ResearchAgent:
    """Search candidates independently and rank available evidence.

    One temporary RSS failure must not cancel research for every other topic.
    """

    def __init__(
        self,
        provider: GoogleNewsRSSProvider,
        *,
        concurrency: int = 2,
        articles_per_topic: int = 5,
    ) -> None:
        if concurrency < 1:
            raise ValueError("concurrency must be at least 1")
        if not 1 <= articles_per_topic <= 20:
            raise ValueError("articles_per_topic must be between 1 and 20")
        self.provider = provider
        self.concurrency = concurrency
        self.articles_per_topic = articles_per_topic

    async def research(
        self,
        topics: list[RankedTopic],
        *,
        now: datetime | None = None,
        language: str = "pl",
        country: str = "PL",
    ) -> list[ResearchedTopic]:
        if not topics:
            return []
        reference_time = now or datetime.now(UTC)
        if reference_time.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        semaphore = asyncio.Semaphore(self.concurrency)

        async def search_one(topic: RankedTopic) -> ResearchedTopic:
            async with semaphore:
                try:
                    articles = await self.provider.search(
                        topic.idea.title,
                        limit=self.articles_per_topic,
                        language=language,
                        country=country,
                    )
                except NewsSearchError as exc:
                    return ResearchedTopic(
                        candidate=topic,
                        articles=(),
                        evidence_score=0.0,
                        final_score=round(topic.score * 0.65, 2),
                        search_error=str(exc),
                    )
            evidence = _evidence_score(articles, reference_time)
            final = round(topic.score * 0.65 + evidence * 0.35, 2)
            return ResearchedTopic(
                candidate=topic,
                articles=tuple(articles),
                evidence_score=evidence,
                final_score=final,
            )

        researched = await asyncio.gather(*(search_one(topic) for topic in topics))
        return sorted(researched, key=lambda item: item.final_score, reverse=True)


def _evidence_score(articles: list[NewsArticle], now: datetime) -> float:
    """Score article volume, source diversity, and recency from 0 to 10."""
    if not articles:
        return 0.0
    volume = min(len(articles), 5) / 5 * 10
    sources = {
        (urlparse(article.url).hostname or "").lower().removeprefix("www.")
        for article in articles
        if urlparse(article.url).hostname
    }
    diversity = min(len(sources), 5) / 5 * 10
    dated = [article.published_at for article in articles if article.published_at]
    if dated:
        age_days = max(0.0, (now - max(dated)).total_seconds() / 86400)
        freshness = max(0.0, 10.0 * (1.0 - age_days / 30.0))
    else:
        freshness = 0.0
    return round(volume * 0.40 + diversity * 0.35 + freshness * 0.25, 2)
