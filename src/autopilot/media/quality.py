"""Technical quality checks for rendered vertical Shorts."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class QualityCheckError(RuntimeError):
    """Raised when a rendered video fails a required quality gate."""


@dataclass(frozen=True)
class QualityReport:
    passed: bool
    duration_seconds: float
    width: int
    height: int
    fps: float
    has_audio: bool
    file_size_bytes: int
    checks: tuple[str, ...]


class VideoQualityChecker:
    """Validate video streams, vertical format, captions, and optional asset rights manifest."""

    def __init__(self, ffprobe_path: str = "ffprobe", timeout_seconds: int = 30) -> None:
        if timeout_seconds < 1:
            raise ValueError("Probe timeout must be positive.")
        self.ffprobe_path = ffprobe_path
        self.timeout_seconds = timeout_seconds

    def check(
        self,
        video_path: Path,
        *,
        captions_path: Path | None = None,
        manifest_path: Path | None = None,
        expected_min_seconds: float = 25,
        expected_max_seconds: float = 65,
    ) -> QualityReport:
        if not video_path.is_file() or video_path.stat().st_size < 10_000:
            raise QualityCheckError("Rendered video is missing or unexpectedly small.")
        if captions_path is not None and (
            not captions_path.is_file() or not captions_path.read_text(encoding="utf-8").strip()
        ):
            raise QualityCheckError("Caption file is missing or empty.")
        checks = ["MP4 file present"]
        if manifest_path is not None:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise QualityCheckError("Production manifest is missing or invalid.") from exc
            assets = manifest.get("visual_assets", []) if isinstance(manifest, dict) else None
            try:
                scene_count = int(manifest.get("scene_count", 0)) if isinstance(manifest, dict) else 0
            except (TypeError, ValueError):
                scene_count = 0
            if (
                not isinstance(assets, list)
                or not assets
                or scene_count < 1
                or len(assets) != scene_count
            ):
                raise QualityCheckError(
                    "Every rendered scene must have a licensed visual asset; "
                    "blank or partially illustrated Shorts are rejected."
                )
            for asset in assets:
                if (
                    not isinstance(asset, dict)
                    or asset.get("rights_confirmed") is not True
                    or not isinstance(asset.get("license"), str)
                    or not asset["license"].strip()
                    or not isinstance(asset.get("attribution"), str)
                    or not asset["attribution"].strip()
                    or not isinstance(asset.get("source_url"), str)
                    or not asset["source_url"].startswith("https://")
                ):
                    raise QualityCheckError("A visual asset is missing confirmed rights metadata.")
            checks.append("all scenes have licensed visual assets")
        if shutil.which(self.ffprobe_path) is None and not Path(self.ffprobe_path).is_file():
            raise QualityCheckError("ffprobe is not installed on this worker.")
        command = [
            self.ffprobe_path, "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of", "json", str(video_path),
        ]
        try:
            completed = subprocess.run(
                command, check=True, capture_output=True, text=True,
                timeout=self.timeout_seconds, shell=False,
            )
            payload = json.loads(completed.stdout)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
            raise QualityCheckError("ffprobe failed to inspect the rendered video.") from exc

        streams = payload.get("streams", [])
        video = next((item for item in streams if item.get("codec_type") == "video"), None)
        audio = any(item.get("codec_type") == "audio" for item in streams)
        if video is None or not audio:
            raise QualityCheckError("Video must contain both video and audio streams.")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        rate = video.get("r_frame_rate", "0/1").split("/")
        fps = float(rate[0]) / float(rate[1]) if len(rate) == 2 and float(rate[1]) else 0.0
        duration = float(payload.get("format", {}).get("duration", 0))
        if width != 1080 or height != 1920:
            raise QualityCheckError("Video must be 1080x1920 vertical.")
        checks.append("1080x1920 vertical resolution")
        if not 29 <= fps <= 31:
            raise QualityCheckError("Video frame rate must be approximately 30 fps.")
        checks.append("approximately 30 fps")
        if not expected_min_seconds <= duration <= expected_max_seconds:
            raise QualityCheckError("Video duration is outside the configured Shorts range.")
        checks.append("duration within configured range")
        checks.append("audio and video streams present")
        if captions_path is not None:
            checks.append("caption file present")
        return QualityReport(
            True, duration, width, height, fps, audio, video_path.stat().st_size, tuple(checks)
        )
