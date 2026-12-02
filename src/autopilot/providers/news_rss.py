"""Keyless news RSS discovery with Google News and Bing News fallback.

RSS results are discovery leads only. Every factual claim must still pass
independent publisher fetching and citation validation before scripting.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, unquote, urlparse
from xml.etree import ElementTree

import httpx


GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"
BING_NEWS_RSS_URL = "https://www.bing.com/news/search"


@dataclass(frozen=True)
class NewsArticle:
    title: str
    url: str
    source: str | None
    published_at: datetime | None
    summary: str | None = None


class NewsSearchError(RuntimeError):
    """Raised when all configured RSS providers fail."""


class GoogleNewsRSSProvider:
    """Search Google News first, then Bing News when Google is empty or unavailable."""

    def __init__(
        self,
        *,
        base_url: str = GOOGLE_NEWS_RSS_URL,
        fallback_url: str | None = BING_NEWS_RSS_URL,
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
        self.fallback_url = fallback_url if base_url == GOOGLE_NEWS_RSS_URL else None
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

        headers = {
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "User-Agent": "Mozilla/5.0 (compatible; AIYouTubeAutopilot/0.1; +https://github.com/Shvvit/ai-youtube-autopilot)",
        }
        feeds: list[tuple[str, dict[str, str]]] = [
            (self.base_url, {
                "q": query.strip(),
                "hl": language,
                "gl": country,
                "ceid": f"{country}:{language}",
            })
        ]
        if self.fallback_url:
            feeds.append((self.fallback_url, {
                "q": query.strip(),
                "format": "rss",
                "setmkt": f"{language}-{country}",
            }))

        failures: list[str] = []
        discovered: list[NewsArticle] = []
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            transport=self.transport,
            follow_redirects=True,
            headers=headers,
        ) as client:
            for feed_url, params in feeds:
                root = None
                last_error: Exception | None = None
                for attempt in range(1, self.max_attempts + 1):
                    try:
                        response = await client.get(feed_url, params=params)
                        response.raise_for_status()
                        root = ElementTree.fromstring(response.content)
                        break
                    except httpx.HTTPStatusError as exc:
                        last_error = exc
                        status = exc.response.status_code
                        if status != 429 and status < 500:
                            break
                    except (httpx.RequestError, ElementTree.ParseError) as exc:
                        last_error = exc
                    if attempt < self.max_attempts and self.retry_delay_seconds:
                        await asyncio.sleep(self.retry_delay_seconds * (2 ** (attempt - 1)))

                if root is None:
                    if last_error is not None:
                        if isinstance(last_error, httpx.HTTPStatusError):
                            detail = f"HTTP {last_error.response.status_code}"
                        else:
                            detail = type(last_error).__name__
                        failures.append(f"{urlparse(feed_url).netloc}: {detail}")
                    continue

                channel = root.find("channel")
                if channel is None:
                    failures.append(f"{urlparse(feed_url).netloc}: RSS channel missing")
                    continue

                discovered.extend(_parse_articles(channel, limit))
                publisher_hosts = {
                    (urlparse(article.url).hostname or "").lower().removeprefix("www.") for article in discovered
                }
                if (
                    len(discovered) >= limit
                    and len(publisher_hosts) >= min(2, limit)
                ):
                    break

        if failures and len(failures) == len(feeds):
            raise NewsSearchError(
                f"News RSS providers failed for query {query[:100]!r}: "
                + "; ".join(failures)
            )
        return _prioritize_source_diversity(discovered, limit)


def _prioritize_source_diversity(
    articles: list[NewsArticle], limit: int
) -> list[NewsArticle]:
    """Merge provider results while preferring distinct publisher hosts."""
    unique: list[NewsArticle] = []
    seen_urls: set[str] = set()
    for article in articles:
        if article.url not in seen_urls:
            seen_urls.add(article.url)
            unique.append(article)

    selected: list[NewsArticle] = []
    seen_hosts: set[str] = set()
    for article in unique:
        host = (urlparse(article.url).hostname or "").lower().removeprefix("www.")
        if host and host not in seen_hosts:
            selected.append(article)
            seen_hosts.add(host)
            if len(selected) >= limit:
                return selected
    for article in unique:
        if article not in selected:
            selected.append(article)
            if len(selected) >= limit:
                break
    return selected


def _parse_articles(channel: ElementTree.Element, limit: int) -> list[NewsArticle]:
    articles: list[NewsArticle] = []
    for item in channel.findall("item"):
        title = (item.findtext("title") or "").strip()
        raw_url = (item.findtext("link") or "").strip()
        url = _publisher_url(raw_url)
        if not title or not url:
            continue
        source_element = item.find("source")
        if source_element is None:
            source_element = item.find("{*}source")
        source = (
            (source_element.text or "").strip()
            if source_element is not None
            else None
        )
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
        if len(articles) >= limit:
            break
    return articles


def _publisher_url(value: str) -> str:
    """Unwrap Bing's apiclick redirect so downstream fetchers see publisher URLs."""
    parsed = urlparse(value)
    if parsed.hostname and parsed.hostname.endswith("bing.com"):
        destination = parse_qs(parsed.query).get("url", [])
        if destination:
            return unquote(destination[0])
    return value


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
