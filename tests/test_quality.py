import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot.media.quality import FFprobeQualityChecker, QualityCheckError


def test_quality_checker_validates_streams_and_vertical_video(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    manifest.write_text(json.dumps({"visual_assets": []}), encoding="utf-8")
    artifact = SimpleNamespace(video_path=video, manifest_path=manifest)
    monkeypatch.setattr("autopilot.media.quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.quality.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout=json.dumps({"streams": [
            {"codec_type": "video", "width": 1080, "height": 1920},
            {"codec_type": "audio"},
        ], "format": {"duration": "42.5"}})
    ))
    report = FFprobeQualityChecker().check(artifact)
    assert report.passed and report.duration_seconds == 42.5


def test_quality_checker_rejects_missing_audio(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    manifest.write_text('{"visual_assets": []}', encoding="utf-8")
    artifact = SimpleNamespace(video_path=video, manifest_path=manifest)
    monkeypatch.setattr("autopilot.media.quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.quality.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout=json.dumps({"streams": [{"codec_type": "video", "width": 1080, "height": 1920}],
                           "format": {"duration": "42"}})
    ))
    with pytest.raises(QualityCheckError, match="both audio and video"):
        FFprobeQualityChecker().check(artifact)
