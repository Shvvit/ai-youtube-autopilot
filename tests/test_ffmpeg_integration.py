import shutil
import subprocess
from pathlib import Path

import pytest

from autopilot.media.quality import VideoQualityChecker
from autopilot.media.render import FFmpegRenderer, VisualAsset
from autopilot.media.voice import VoiceArtifact


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg and FFprobe are required for the real-render smoke test.",
)


def _run(command: list[str]) -> None:
    subprocess.run(
        command, check=True, capture_output=True, text=True, timeout=90, shell=False
    )


def test_real_multiscene_render_passes_ffprobe_quality_gate(tmp_path: Path) -> None:
    audio_path = tmp_path / "tone.mp3"
    _run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-c:a", "libmp3lame", "-b:a", "64k", str(audio_path),
    ])

    colors = ("red", "blue", "green")
    assets = []
    for index, color in enumerate(colors, start=1):
        image_path = tmp_path / f"scene-{index}.png"
        _run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c={color}:s=64x64:r=1",
            "-frames:v", "1", str(image_path),
        ])
        assets.append(VisualAsset(
            path=image_path,
            source_url=f"https://commons.wikimedia.org/wiki/File:scene-{index}.png",
            license_name="CC0 1.0",
            attribution=f"Test creator {index}",
            rights_confirmed=True,
        ))

    captions_path = tmp_path / "captions.srt"
    captions_path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nOffline FFmpeg integration test\n",
        encoding="utf-8",
    )
    voice = VoiceArtifact(
        audio_path=audio_path,
        captions_path=captions_path,
        voice="en-US-AriaNeural",
        estimated_duration_seconds=30,
        duration_seconds=2.0,
        timing_is_estimated=True,
    )

    rendered = FFmpegRenderer(timeout_seconds=90).render(
        voice, tmp_path / "render", scene_assets=assets, duration_seconds=30,
        title="Offline FFmpeg smoke test",
    )
    report = VideoQualityChecker(timeout_seconds=30).check(
        rendered.video_path,
        captions_path=captions_path,
        manifest_path=rendered.manifest_path,
        expected_min_seconds=25,
        expected_max_seconds=65,
    )

    assert report.passed
    assert report.width == 1080
    assert report.height == 1920
    assert report.has_audio
    assert 29 <= report.fps <= 31
    assert 29.5 <= report.duration_seconds <= 30.5
