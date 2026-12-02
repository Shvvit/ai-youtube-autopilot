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


class FakeVoiceProvider:
    def __init__(self, duration):
        self.duration = duration

    async def synthesize(self, script, output_dir, *, language="Polish"):
        output_dir.mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(
            audio_path=output_dir / "narration.mp3",
            captions_path=output_dir / "captions.srt",
            voice="test",
            duration_seconds=self.duration,
        )


class FakeRenderer:
    def __init__(self):
        self.duration_seconds = None

    def render(self, voice, output_dir, **kwargs):
        self.duration_seconds = kwargs["duration_seconds"]
        return SimpleNamespace(
            video_path=output_dir / "short.mp4",
            manifest_path=output_dir / "manifest.json",
        )


@pytest.mark.parametrize(
    ("voice_duration", "expected_duration"),
    [(24.984, 30.0), (30.0, 30.0), (42.5, 42.5)],
)
def test_pipeline_renders_with_safe_minimum_duration(
    tmp_path: Path, voice_duration: float, expected_duration: float
):
    renderer = FakeRenderer()
    pipeline = ProductionPipeline(
        FakeScriptAgent(),
        FakeVoiceProvider(voice_duration),
        renderer,
    )

    asyncio.run(pipeline.produce(report=SimpleNamespace(), output_dir=tmp_path))

    assert renderer.duration_seconds == expected_duration
