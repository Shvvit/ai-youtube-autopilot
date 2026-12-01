import asyncio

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
