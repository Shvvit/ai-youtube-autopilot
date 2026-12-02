"""Conservative Wikimedia Commons visual discovery with explicit rights review."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import urlsplit

import httpx


class AssetDiscoveryError(RuntimeError):
    """Raised when an asset cannot be safely discovered or downloaded."""


@dataclass(frozen=True)
class CommonsCandidate:
    title: str
    image_url: str
    page_url: str
    license_name: str
    attribution: str
    requires_human_review: bool = True


class WikimediaCommonsProvider:
    """Search Commons for reusable images; never treat discovery as rights approval."""

    API_URL = "https://commons.wikimedia.org/w/api.php"
    ALLOWED_LICENSE_PREFIXES = ("CC0", "Public domain")

    @classmethod
    def _allowed_license(cls, value: str) -> bool:
        return value.startswith(cls.ALLOWED_LICENSE_PREFIXES) or bool(
            re.fullmatch(r"CC BY(?:-SA)? (?:2\.0|3\.0|4\.0)", value)
        )

    def __init__(self, timeout_seconds: float = 15, max_bytes: int = 20_000_000) -> None:
        if timeout_seconds <= 0 or max_bytes < 1024:
            raise ValueError("Invalid asset provider limits.")
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes

    async def search(self, query: str, *, limit: int = 8) -> list[CommonsCandidate]:
        if not query.strip() or not 1 <= limit <= 20:
            raise ValueError("A query and a limit between 1 and 20 are required.")
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
            "gsrlimit": limit, "prop": "imageinfo", "iiprop": "url|extmetadata",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                headers={
                    "User-Agent": "AIYouTubeAutopilot/0.1 (+https://github.com/Shvvit/ai-youtube-autopilot)"
                },
            ) as client:
                response = await client.get(self.API_URL, params=params)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AssetDiscoveryError("Wikimedia Commons search failed.") from exc

        if not isinstance(payload, dict):
            raise AssetDiscoveryError("Wikimedia Commons returned an invalid JSON object.")
        query = payload.get("query", {})
        if not isinstance(query, dict):
            raise AssetDiscoveryError("Wikimedia Commons response is missing its query object.")
        pages = query.get("pages", {})
        if not isinstance(pages, dict):
            raise AssetDiscoveryError("Wikimedia Commons response contains invalid page metadata.")

        candidates: list[CommonsCandidate] = []
        for page in pages.values():
            if not isinstance(page, dict):
                continue
            imageinfo = page.get("imageinfo")
            if not isinstance(imageinfo, list) or not imageinfo or not isinstance(imageinfo[0], dict):
                continue
            info = imageinfo[0]
            metadata = info.get("extmetadata", {})
            if not isinstance(metadata, dict):
                continue
            license_name = self._metadata_value(metadata.get("LicenseShortName"))
            if not self._allowed_license(license_name):
                continue
            image_url = info.get("url", "")
            page_url = info.get("descriptionurl", "")
            if not isinstance(image_url, str) or not isinstance(page_url, str):
                continue
            try:
                parsed = urlsplit(image_url)
                page_parts = urlsplit(page_url)
                image_port, page_port = parsed.port, page_parts.port
            except ValueError:
                continue
            if (
                parsed.scheme != "https"
                or parsed.hostname != "upload.wikimedia.org"
                or parsed.username is not None
                or parsed.password is not None
                or image_port not in {None, 443}
            ):
                continue
            if (
                page_parts.scheme != "https"
                or page_parts.hostname != "commons.wikimedia.org"
                or page_parts.username is not None
                or page_parts.password is not None
                or page_port not in {None, 443}
            ):
                continue
            artist = self._metadata_value(metadata.get("Artist"))
            credit = self._metadata_value(metadata.get("Credit"))
            attribution = artist or credit
            if not attribution:
                continue
            candidates.append(CommonsCandidate(
                title=page.get("title", "Untitled"),
                image_url=image_url,
                page_url=page_url,
                license_name=license_name,
                attribution=attribution,
                requires_human_review=not license_name.startswith(("CC0", "Public domain")),
            ))
        return candidates

    @staticmethod
    def _metadata_value(value: object) -> str:
        if not isinstance(value, dict):
            return ""
        raw = value.get("value", "")
        if not isinstance(raw, str):
            return ""
        # Commons extmetadata may contain HTML; retain a conservative plain-text label.
        import re
        return re.sub(r"<[^>]*>", " ", raw).replace("&nbsp;", " ").strip()

    async def download(
        self, candidate: CommonsCandidate, destination: Path, *, rights_confirmed: bool
    ) -> Path:
        if not rights_confirmed:
            raise AssetDiscoveryError("Human rights review is required before downloading an asset.")
        try:
            parsed = urlsplit(candidate.image_url)
            image_port = parsed.port
        except ValueError as exc:
            raise AssetDiscoveryError("Image URL is malformed.") from exc
        if (
            parsed.scheme != "https"
            or parsed.hostname != "upload.wikimedia.org"
            or parsed.username is not None
            or parsed.password is not None
            or image_port not in {None, 443}
        ):
            raise AssetDiscoveryError("Image URL is outside the approved Wikimedia host.")
        if not self._allowed_license(candidate.license_name):
            raise AssetDiscoveryError("Image license is not on the reusable-license allowlist.")
        suffix = Path(parsed.path).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise AssetDiscoveryError("Unsupported raster image format.")
        try:
            async with (
                httpx.AsyncClient(
                    timeout=self.timeout_seconds,
                    follow_redirects=False,
                    headers={
                        "User-Agent": "AIYouTubeAutopilot/0.1 (+https://github.com/Shvvit/ai-youtube-autopilot)"
                    },
                ) as client,
                client.stream("GET", candidate.image_url) as response,
            ):
                response.raise_for_status()
                if "image/" not in response.headers.get("content-type", "").lower():
                    raise AssetDiscoveryError("Wikimedia URL did not return an image.")
                length = int(response.headers.get("content-length", "0") or 0)
                if length > self.max_bytes:
                    raise AssetDiscoveryError("Image exceeds the configured download limit.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                total = 0
                with destination.open("wb") as output:
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > self.max_bytes:
                            raise AssetDiscoveryError("Image exceeds the configured download limit.")
                        output.write(chunk)
        except AssetDiscoveryError:
            destination.unlink(missing_ok=True)
            raise
        except (httpx.HTTPError, OSError, ValueError) as exc:
            destination.unlink(missing_ok=True)
            raise AssetDiscoveryError("Wikimedia image download failed.") from exc
        return destination
