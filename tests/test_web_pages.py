import asyncio
import json

import httpx
import pytest

from autopilot.providers.web_pages import PageFetchError, WebPageFetcher, _validate_url


def test_rejects_private_ip_localhost_credentials_and_unusual_ports() -> None:
    for url in (
        "http://127.0.0.1/private",
        "http://[::1]/",
        "http://localhost/",
        "https://user:pass@example.com/",
        "https://example.com:8443/",
        "https://example.com:80/",
        "http://example.com:443/",
    ):
        with pytest.raises(PageFetchError):
            _validate_url(url)


def test_fetch_extracts_readable_text_and_ignores_script_and_navigation() -> None:
    html = b"""<html><head><title>Example story</title><script>secret()</script></head>
    <body><nav>Menu hidden</nav><main><h1>Headline</h1><p>"""
    html += b"Useful reporting text. " * 8
    html += b"</p></main><footer>Footer hidden</footer></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, content=html)

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )
    page = asyncio.run(fetcher.fetch("https://example.com/story"))
    assert page.title == "Example story"
    assert "Useful reporting text" in page.text
    assert "secret" not in page.text
    assert "Menu hidden" not in page.text
    assert page.status_code == 200


def test_fetch_rejects_non_html_and_redirect_to_private_ip() -> None:
    def non_html(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(non_html),
        resolver=lambda host: ["93.184.216.34"],
    )
    with pytest.raises(PageFetchError, match="HTML"):
        asyncio.run(fetcher.fetch("https://example.com/file"))

    def redirect(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(redirect),
        resolver=lambda host: ["93.184.216.34"],
    )
    with pytest.raises(PageFetchError):
        asyncio.run(fetcher.fetch("https://example.com/redirect"))


def test_fetch_enforces_body_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            content=b"<html><body>" + b"x" * 1000 + b"</body></html>",
        )

    fetcher = WebPageFetcher(
        max_bytes=100,
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )
    with pytest.raises(PageFetchError, match="size limit"):
        asyncio.run(fetcher.fetch("https://example.com/large"))


def test_fetch_resolves_google_news_rss_link_before_fetching_publisher() -> None:
    article_id = "CBMi-test-article"
    publisher_url = "https://publisher.example/story"
    publisher_html = (
        "<html><head><title>Publisher story</title></head><body><main><p>"
        + "Independent reporting with enough readable text for fact checking. " * 4
        + "</p></main></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.host == "news.google.com":
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=(
                    '<html><body><div data-n-a-sg="signature-value" '
                    'data-n-a-ts="123456789"></div></body></html>'
                ),
            )
        if request.method == "POST" and request.url.host == "news.google.com":
            payload = json.dumps([None, publisher_url])
            response = [[["wrb.fr", "Fbv4je", payload, None, None, None, "generic"]]]
            return httpx.Response(200, text=")]}'\n" + json.dumps(response))
        if request.method == "GET" and request.url.host == "publisher.example":
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=publisher_html,
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    fetcher = WebPageFetcher(
        transport=httpx.MockTransport(handler),
        resolver=lambda host: ["93.184.216.34"],
    )
    page = asyncio.run(fetcher.fetch(
        f"https://news.google.com/rss/articles/{article_id}?oc=5"
    ))
    assert page.final_url == publisher_url
    assert page.title == "Publisher story"
    assert "Independent reporting" in page.text
