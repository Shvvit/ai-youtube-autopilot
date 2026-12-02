"""Small, keyless Google News RSS search provider.

This is a lightweight discovery signal, not a complete web search engine or proof
that a subject is trending. Results must be opened and checked before scripting.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx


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
    """Search Google News RSS without an API key, with bounded transient retries."""

    def __init__(
        self,
        *,
        base_url: str = GOOGLE_NEWS_RSS_URL,
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
        max_attempts: int = 3,
        retry_delay_seconds: float = 0.75,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds cannot be negative")
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        self.max_attempts = max_attempts
        self.retry_delay_seconds = retry_delay_seconds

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
        headers = {
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "User-Agent": "Mozilla/5.0 (compatible; AIYouTubeAutopilot/0.1; +https://github.com/Shvvit/ai-youtube-autopilot)",
        }
        last_error: Exception | None = None
        root = None

        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            transport=self.transport,
            follow_redirects=True,
            headers=headers,
        ) as client:
            for attempt in range(1, self.max_attempts + 1):
                try:
                    response = await client.get(self.base_url, params=params)
                    response.raise_for_status()
                    root = ElementTree.fromstring(response.content)
                    break
                except httpx.HTTPStatusError as exc:
                    last_error = exc
                    status = exc.response.status_code
                    retryable = status == 429 or status >= 500
                    if not retryable or attempt == self.max_attempts:
                        raise NewsSearchError(
                            f"Google News RSS returned HTTP {status} "
                            f"for query {query[:100]!r}."
                        ) from exc
                except (httpx.RequestError, ElementTree.ParseError) as exc:
                    last_error = exc
                    if attempt == self.max_attempts:
                        detail = (
                            f"invalid XML ({type(exc).__name__})"
                            if isinstance(exc, ElementTree.ParseError)
                            else f"network error ({type(exc).__name__}: {exc})"
                        )
                        raise NewsSearchError(
                            f"Google News RSS {detail} for query {query[:100]!r} "
                            f"after {self.max_attempts} attempts."
                        ) from exc

                if self.retry_delay_seconds:
                    await asyncio.sleep(self.retry_delay_seconds * (2 ** (attempt - 1)))

        if root is None:
            raise NewsSearchError(
                f"Google News RSS request failed for query {query[:100]!r}: {last_error}"
            )

        channel = root.find("channel")
        if channel is None:
            raise NewsSearchError(
                f"Google News RSS returned XML without an RSS channel for query {query[:100]!r}."
            )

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
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
