from types import SimpleNamespace

from autopilot.media.visuals import VisualAssetAgent
from autopilot.agents.storyboard import Storyboard, StoryboardScene
from autopilot.media.render import VisualAsset


class FakeCommons:
    def __init__(self):
        self.search_count = 0

    async def search(self, query, *, limit):
        self.search_count += 1
        suffix = self.search_count
        return [
            SimpleNamespace(license_name="CC BY 4.0", image_url=f"https://upload.wikimedia.org/a{suffix}.jpg", requires_human_review=True),
            SimpleNamespace(license_name="CC0 1.0", image_url=f"https://upload.wikimedia.org/b{suffix}.jpg",
                            page_url=f"https://commons.wikimedia.org/wiki/File:b{suffix}.jpg",
                            attribution="Creator", requires_human_review=False),
        ]

    async def download(self, candidate, destination, *, rights_confirmed):
        assert rights_confirmed is True
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"image")
        return destination


def test_visual_agent_only_auto_selects_cc0_and_public_domain(tmp_path):
    storyboard = Storyboard(title="Test storyboard", scenes=[
        StoryboardScene(scene_number=1, narration="A sufficiently long narration excerpt",
                        duration_seconds=10, visual_query="space telescope",
                        visual_direction="Show a telescope in orbit", claim_refs=["Verified claim"])
    ] * 3)
    agent = VisualAssetAgent(FakeCommons(), tmp_path / "assets")
    import asyncio
    assets = asyncio.run(agent.select(storyboard))
    assert len(assets) == 3
    assert all(isinstance(asset, VisualAsset) for asset in assets)
    assert all(asset.license_name.startswith("CC0") for asset in assets)
    assert all(asset.rights_confirmed for asset in assets)
