"""Small, keyless Google News RSS search provider.

This is a lightweight discovery signal, not a complete web search engine or proof
that a subject is trending. Results must be opened and checked before scripting.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import httpx
from xml.etree import ElementTree


GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"


@dataclass(frozen=True)
class NewsArticle:
    title: str
    url: str
    source: str | None
    published_at: datetime | None
    summary: str | None = None


class NewsSearchError(RuntimeError):
    """Raised when the RSS provider cannot return usable search results."""


class GoogleNewsRSSProvider:
    """Search Google News RSS without an API key."""

    def __init__(
        self,
        *,
        base_url: str = GOOGLE_NEWS_RSS_URL,
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    async def search(
        self,
        query: str,
        *,
        limit: int = 5,
        language: str = "pl",
        country: str = "PL",
    ) -> list[NewsArticle]:
        if not query.strip():
            raise ValueError("query must not be empty")
        if not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")

        params = {
            "q": query.strip(),
            "hl": language,
            "gl": country,
            "ceid": f"{country}:{language}",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, transport=self.transport
            ) as client:
                response = await client.get(self.base_url, params=params)
                response.raise_for_status()
                root = ElementTree.fromstring(response.content)
        except (httpx.HTTPError, ElementTree.ParseError) as exc:
            raise NewsSearchError("News RSS search failed.") from exc

        channel = root.find("channel")
        if channel is None:
            raise NewsSearchError("News RSS response did not contain a channel.")

        articles: list[NewsArticle] = []
        for item in channel.findall("item")[:limit]:
            title = (item.findtext("title") or "").strip()
            url = (item.findtext("link") or "").strip()
            if not title or not url:
                continue
            source_element = item.find("source")
            source = (source_element.text or "").strip() if source_element is not None else None
            if not source:
                source = urlparse(url).netloc.removeprefix("www.") or None
            raw_date = item.findtext("pubDate")
            published_at = _parse_date(raw_date)
            summary = (item.findtext("description") or "").strip() or None
            articles.append(
                NewsArticle(
                    title=title,
                    url=url,
                    source=source,
                    published_at=published_at,
                    summary=summary,
                )
            )
        return articles


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
