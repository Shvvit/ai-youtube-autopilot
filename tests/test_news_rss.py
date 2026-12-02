import asyncio

import httpx

from autopilot.providers.news_rss import GoogleNewsRSSProvider


RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Search</title>
<item><title>Nowy przełom</title><link>https://example.com/story</link>
<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
<source url="https://example.com">Example News</source>
<description>Opis artykułu</description></item>
</channel></rss>""".encode()


def test_google_news_rss_parses_article_fields() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "sztuczna inteligencja"
        return httpx.Response(200, content=RSS)

    provider = GoogleNewsRSSProvider(transport=httpx.MockTransport(handler))
    articles = asyncio.run(provider.search("sztuczna inteligencja"))

    assert len(articles) == 1
    assert articles[0].title == "Nowy przełom"
    assert articles[0].source == "Example News"
    assert articles[0].published_at is not None
    assert articles[0].url == "https://example.com/story"



def test_google_news_rss_retries_temporary_server_errors() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, text="temporary unavailable")
        return httpx.Response(200, content=RSS)

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler),
        max_attempts=2,
        retry_delay_seconds=0,
    )
    articles = asyncio.run(provider.search("test"))

    assert calls == 2
    assert len(articles) == 1


def test_google_news_rss_reports_permanent_http_errors_without_retry() -> None:
    from autopilot.providers.news_rss import NewsSearchError

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(403, text="forbidden")

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler),
        max_attempts=3,
        retry_delay_seconds=0,
    )

    try:
        asyncio.run(provider.search("test"))
    except NewsSearchError as exc:
        assert "HTTP 403" in str(exc)
    else:
        raise AssertionError("Expected NewsSearchError")

    assert calls == 1
