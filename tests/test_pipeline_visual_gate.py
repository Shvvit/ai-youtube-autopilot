import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot.media.pipeline import ProductionPipeline


class FakeScriptAgent:
    async def generate(self, report, *, language):
        return SimpleNamespace(
            title="Test Short",
            model_dump=lambda **kwargs: {"title": "Test Short"},
        )


class FakeStoryboardAgent:
    async def create(self, script):
        scenes = [
            SimpleNamespace(scene_number=1),
            SimpleNamespace(scene_number=2),
            SimpleNamespace(scene_number=3),
        ]
        return SimpleNamespace(
            scenes=scenes,
            model_dump=lambda **kwargs: {"scenes": [1, 2, 3]},
        )


class FakeVisualAgent:
    async def select(self, storyboard, output_dir):
        return [None, None, None]


class NeverVoiceProvider:
    async def synthesize(self, script, output_dir, *, language="Polish"):
        raise AssertionError("Voice synthesis must not start without scene visuals.")


class NeverRenderer:
    def render(self, *args, **kwargs):
        raise AssertionError("Rendering must not start without scene visuals.")


def test_pipeline_rejects_missing_visuals_before_voice_or_render(tmp_path: Path):
    pipeline = ProductionPipeline(
        FakeScriptAgent(),
        NeverVoiceProvider(),
        NeverRenderer(),
        storyboard_agent=FakeStoryboardAgent(),
        visual_agent=FakeVisualAgent(),
    )

    with pytest.raises(ValueError, match="visually incomplete.*scene"):
        asyncio.run(pipeline.produce(report=SimpleNamespace(), output_dir=tmp_path))
