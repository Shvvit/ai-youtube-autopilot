"""Bounded HTML fetching for public research sources.

This is deliberately not a general-purpose browser: no JavaScript, cookies, or
private-network access. Deployments should additionally enforce outbound network
egress rules because DNS preflight alone cannot eliminate DNS-rebinding races.
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import ClassVar
from urllib.parse import urljoin, urlsplit

import httpx


class PageFetchError(RuntimeError):
    """A source page could not be fetched safely or parsed."""


@dataclass(frozen=True)
class FetchedPage:
    url: str
    final_url: str
    title: str
    text: str
    fetched_at: datetime
    status_code: int


class _TextExtractor(HTMLParser):
    _SKIP: ClassVar[set[str]] = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"}
    _BLOCK: ClassVar[set[str]] = {"p", "div", "article", "section", "main", "h1", "h2", "h3", "h4", "li", "br"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.title_depth = 0
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self.skip_depth += 1
        if tag == "title":
            self.title_depth += 1
        if not self.skip_depth and tag in self._BLOCK:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title" and self.title_depth:
            self.title_depth -= 1
        if not self.skip_depth and tag in self._BLOCK:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.title_depth:
            self.title_parts.append(data)
        if not self.skip_depth:
            self.text_parts.append(data)


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


def _validate_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise PageFetchError("Malformed source URL.") from exc
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise PageFetchError("Only absolute HTTP(S) source URLs are allowed.")
    if parts.username is not None or parts.password is not None:
        raise PageFetchError("URLs containing credentials are not allowed.")
    if port not in {None, 80, 443}:
        raise PageFetchError("Non-standard URL ports are not allowed.")
    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise PageFetchError("Localhost sources are not allowed.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not ip.is_global:
            raise PageFetchError("Non-public IP addresses are not allowed.")
    return url


def _resolve_public(host: str) -> list[str]:
    try:
        records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise PageFetchError("Could not resolve source host.") from exc
    addresses = list(dict.fromkeys(record[4][0] for record in records))
    if not addresses:
        raise PageFetchError("Source host has no address records.")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise PageFetchError("Source host resolved to an invalid address.") from exc
        if not ip.is_global:
            raise PageFetchError("Source host resolves to a non-public IP address.")
    return addresses


class WebPageFetcher:
    """Fetch small public HTML pages with redirect, timeout, and size limits."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 12.0,
        max_bytes: int = 1_500_000,
        max_redirects: int = 3,
        max_text_chars: int = 30_000,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver=_resolve_public,
    ) -> None:
        if timeout_seconds <= 0 or max_bytes < 1 or max_redirects < 0 or max_text_chars < 1:
            raise ValueError("Fetcher limits must be positive (redirects may be zero).")
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.max_text_chars = max_text_chars
        self.transport = transport
        self.resolver = resolver

    async def fetch(self, url: str) -> FetchedPage:
        current = _validate_url(url)
        headers = {"User-Agent": "AI-Youtube-Autopilot-Research/0.1 (+public-source-reader)"}
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
                follow_redirects=False,
                headers=headers,
            ) as client:
                for redirect_count in range(self.max_redirects + 1):
                    current = _validate_url(current)
                    host = urlsplit(current).hostname
                    assert host is not None
                    await asyncio.to_thread(self.resolver, host)
                    async with client.stream("GET", current) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            location = response.headers.get("location")
                            if not location or redirect_count >= self.max_redirects:
                                raise PageFetchError("Source redirect limit reached or location missing.")
                            current = urljoin(current, location)
                            continue
                        response.raise_for_status()
                        content_type = response.headers.get("content-type", "").lower()
                        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                            raise PageFetchError("Source did not return HTML.")
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > self.max_bytes:
                                raise PageFetchError("Source page exceeds the configured size limit.")
                        encoding = response.encoding or "utf-8"
                        html = bytes(body).decode(encoding, errors="replace")
                        parser = _TextExtractor()
                        parser.feed(html)
                        title = _normalize_text(" ".join(parser.title_parts))[:300]
                        text = _normalize_text(" ".join(parser.text_parts))[: self.max_text_chars]
                        if len(text) < 80:
                            raise PageFetchError("Source page contains too little readable text.")
                        return FetchedPage(
                            url=url,
                            final_url=str(response.url),
                            title=title or urlsplit(current).hostname or "Untitled source",
                            text=text,
                            fetched_at=datetime.now(UTC),
                            status_code=response.status_code,
                        )
        except PageFetchError:
            raise
        except (httpx.HTTPError, UnicodeError, ValueError) as exc:
            raise PageFetchError("Could not fetch or decode source page.") from exc
        raise PageFetchError("Source page could not be fetched.")
