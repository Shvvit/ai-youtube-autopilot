import json
from types import SimpleNamespace

import pytest

from autopilot.media.quality import QualityCheckError, VideoQualityChecker


def test_quality_checker_validates_streams_vertical_video_and_duration(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    captions = tmp_path / "captions.srt"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    captions.write_text("1\\n00:00:00,000 --> 00:00:02,000\\nTest\\n", encoding="utf-8")
    manifest.write_text(json.dumps({
        "scene_count": 1,
        "visual_assets": [{
            "rights_confirmed": True, "license": "CC0", "attribution": "Test creator",
            "source_url": "https://commons.wikimedia.org/wiki/File:Test.jpg"
        }],
    }), encoding="utf-8")
    monkeypatch.setattr("autopilot.media.quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.quality.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout=json.dumps({"streams": [
            {"codec_type": "video", "width": 1080, "height": 1920, "r_frame_rate": "30/1"},
            {"codec_type": "audio"},
        ], "format": {"duration": "42.5"}})
    ))
    report = VideoQualityChecker().check(video, captions_path=captions, manifest_path=manifest)
    assert report.passed and report.duration_seconds == 42.5
    assert report.fps == 30


def test_quality_checker_rejects_missing_audio(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"x" * 12000)
    monkeypatch.setattr("autopilot.media.quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.quality.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout=json.dumps({"streams": [
            {"codec_type": "video", "width": 1080, "height": 1920, "r_frame_rate": "30/1"}
        ], "format": {"duration": "42"}})
    ))
    with pytest.raises(QualityCheckError, match="both video and audio"):
        VideoQualityChecker().check(video)


def test_quality_checker_rejects_unconfirmed_asset_rights(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    manifest.write_text(json.dumps({"scene_count": 1, "visual_assets": [
        {"rights_confirmed": False, "license": "CC BY", "attribution": "Creator"}
    ]}), encoding="utf-8")
    with pytest.raises(QualityCheckError, match="rights metadata"):
        VideoQualityChecker().check(video, manifest_path=manifest)


def test_quality_checker_rejects_empty_visual_manifest(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    manifest.write_text(json.dumps({"scene_count": 3, "visual_assets": []}), encoding="utf-8")
    with pytest.raises(QualityCheckError, match="Every rendered scene"):
        VideoQualityChecker().check(video, manifest_path=manifest)


def test_quality_checker_rejects_non_boolean_rights_confirmation(tmp_path):
    video = tmp_path / "short.mp4"
    manifest = tmp_path / "production-manifest.json"
    video.write_bytes(b"x" * 12000)
    manifest.write_text(json.dumps({
        "scene_count": 1,
        "visual_assets": [{
            "rights_confirmed": "true",
            "license": "CC0",
            "attribution": "Test creator",
            "source_url": "https://commons.wikimedia.org/wiki/File:Test.jpg",
        }],
    }), encoding="utf-8")
    with pytest.raises(QualityCheckError, match="confirmed rights metadata"):
        VideoQualityChecker().check(video, manifest_path=manifest)
