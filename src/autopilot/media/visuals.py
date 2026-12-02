"""Conservative automated visual selection using CC0/public-domain Commons files."""
from __future__ import annotations

from pathlib import Path

from autopilot.agents.storyboard import Storyboard
from autopilot.media.render import VisualAsset
from autopilot.providers.wikimedia_commons import (
    AssetDiscoveryError, WikimediaCommonsProvider,
)


class VisualAssetAgent:
    """Download only CC0/public-domain candidates; other licenses need human review."""

    def __init__(self, provider: WikimediaCommonsProvider, asset_dir: Path) -> None:
        self.provider = provider
        self.asset_dir = asset_dir

    async def select(
        self, storyboard: Storyboard, asset_dir: Path | None = None
    ) -> list[VisualAsset | None]:
        destination_dir = asset_dir or self.asset_dir
        destination_dir.mkdir(parents=True, exist_ok=True)
        selected: list[VisualAsset | None] = []
        used_image_urls: set[str] = set()
        for scene in storyboard.scenes:
            try:
                candidates = await self.provider.search(scene.visual_query, limit=8)
            except AssetDiscoveryError:
                selected.append(None)
                continue
            asset = None
            for index, candidate in enumerate(candidates):
                license_name = candidate.license_name.casefold()
                if candidate.requires_human_review or not license_name.startswith(("cc0", "public domain")):
                    continue
                if candidate.image_url in used_image_urls:
                    continue
                suffix = Path(candidate.image_url.split("?", 1)[0]).suffix.lower()
                destination = destination_dir / f"scene-{scene.scene_number}-{index}{suffix}"
                try:
                    path = await self.provider.download(
                        candidate, destination, rights_confirmed=True
                    )
                except AssetDiscoveryError:
                    continue
                used_image_urls.add(candidate.image_url)
                asset = VisualAsset(
                    path=path, source_url=candidate.page_url,
                    license_name=candidate.license_name,
                    attribution=candidate.attribution, rights_confirmed=True,
                )
                break
            selected.append(asset)
        return selected
