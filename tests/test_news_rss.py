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

    assert calls == 3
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

    assert calls == 2


def test_google_results_survive_permanent_bing_fallback_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "news.google.com":
            return httpx.Response(200, content=RSS)
        return httpx.Response(403, text="Bing forbidden")

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler),
        max_attempts=1,
        retry_delay_seconds=0,
    )
    articles = asyncio.run(provider.search("test"))

    assert len(articles) == 1
    assert articles[0].url == "https://example.com/story"


def test_google_news_empty_feed_falls_back_to_bing_and_unwraps_publisher_url() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host or "")
        if request.url.host == "news.google.com":
            return httpx.Response(
                200,
                content=b'<rss version="2.0"><channel><title>Empty</title></channel></rss>',
            )
        bing_rss = """<?xml version="1.0"?>
        <rss version="2.0"><channel><title>Bing</title>
        <item>
          <title>Wiadomość z Bing</title>
          <link>https://www.bing.com/news/apiclick.aspx?ref=1&amp;url=https%3A%2F%2Fpublisher.example%2Farticle</link>
          <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
          <description>Opis z Bing</description>
        </item></channel></rss>"""
        return httpx.Response(200, content=bing_rss.encode())

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler),
        max_attempts=1,
        retry_delay_seconds=0,
    )
    articles = asyncio.run(provider.search("sztuczna inteligencja"))

    assert calls == ["news.google.com", "www.bing.com"]
    assert len(articles) == 1
    assert articles[0].title == "Wiadomość z Bing"
    assert articles[0].url == "https://publisher.example/article"
    assert articles[0].source == "publisher.example"


def test_google_results_are_merged_with_bing_for_publisher_diversity() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "news.google.com":
            return httpx.Response(200, content=RSS)
        bing_rss = RSS.decode().replace(
            "https://example.com/story", "https://second.example/story"
        ).replace("Example News", "Second News")
        return httpx.Response(200, content=bing_rss.encode())

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler), max_attempts=1, retry_delay_seconds=0
    )
    articles = asyncio.run(provider.search("sztuczna inteligencja", limit=5))

    assert {article.url for article in articles} == {
        "https://example.com/story", "https://second.example/story"
    }


def test_custom_feed_does_not_call_default_fallback() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host or "")
        return httpx.Response(
            200,
            content=b'<rss version="2.0"><channel><title>Empty</title></channel></rss>',
        )

    provider = GoogleNewsRSSProvider(
        base_url="https://rss.example/search",
        transport=httpx.MockTransport(handler),
        max_attempts=1,
        retry_delay_seconds=0,
    )
    assert asyncio.run(provider.search("test")) == []
    assert calls == ["rss.example"]


def test_google_news_skips_bing_when_google_already_fills_the_limit() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host or "")
        if request.url.host == "news.google.com":
            return httpx.Response(200, content=RSS)
        raise AssertionError("Bing should not be queried when Google fills the result limit.")

    provider = GoogleNewsRSSProvider(
        transport=httpx.MockTransport(handler),
        max_attempts=1,
        retry_delay_seconds=0,
    )
    articles = asyncio.run(provider.search("test", limit=1))

    assert len(articles) == 1
    assert calls == ["news.google.com"]
