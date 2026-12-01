"""FFmpeg renderer intended to run on a remote worker, not the user's PC."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from autopilot.media.voice import VoiceArtifact


class RenderError(RuntimeError):
    """Raised when a render cannot be completed or validated."""


@dataclass(frozen=True)
class VisualAsset:
    path: Path
    source_url: str
    license_name: str
    attribution: str
    rights_confirmed: bool


@dataclass(frozen=True)
class RenderArtifact:
    video_path: Path
    manifest_path: Path
    width: int = 1080
    height: int = 1920
    fps: int = 30


class FFmpegRenderer:
    """Create a vertical MP4 with burned-in captions and optional cleared background image."""

    def __init__(self, ffmpeg_path: str = "ffmpeg", timeout_seconds: int = 240) -> None:
        if timeout_seconds < 1:
            raise ValueError("Render timeout must be positive.")
        self.ffmpeg_path = ffmpeg_path
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _validate_asset(asset: VisualAsset | None) -> None:
        if asset is None:
            return
        if not asset.rights_confirmed:
            raise RenderError("Visual asset rights have not been confirmed.")
        if not asset.license_name.strip() or not asset.attribution.strip():
            raise RenderError("Visual asset requires license and attribution metadata.")
        parts = urlsplit(asset.source_url)
        if parts.scheme != "https" or not parts.hostname:
            raise RenderError("Visual asset source must be an HTTPS URL.")
        if asset.path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise RenderError("Visual asset must be a supported raster image.")
        if not asset.path.is_file() or asset.path.stat().st_size > 20_000_000:
            raise RenderError("Visual asset is missing or exceeds the 20 MB limit.")

    @staticmethod
    def _filter_path(path: Path) -> str:
        value = path.resolve().as_posix()
        return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")

    def render(
        self,
        voice: VoiceArtifact,
        output_dir: Path,
        *,
        background: VisualAsset | None = None,
        title: str = "AI YouTube Autopilot",
    ) -> RenderArtifact:
        self._validate_asset(background)
        if not voice.audio_path.is_file() or not voice.captions_path.is_file():
            raise RenderError("Voice artifact is incomplete.")
        if voice.audio_path.stat().st_size < 1024:
            raise RenderError("Narration audio is unexpectedly small.")
        if shutil.which(self.ffmpeg_path) is None and not Path(self.ffmpeg_path).is_file():
            raise RenderError("FFmpeg is not installed on this worker.")

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "short.mp4"
        subtitle_filter = f"subtitles='{self._filter_path(voice.captions_path)}'"
        if background is None:
            command = [
                self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=0x101820:s=1080x1920:r=30",
                "-i", str(voice.audio_path),
                "-vf", subtitle_filter,
            ]
        else:
            command = [
                self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                "-loop", "1", "-framerate", "30", "-i", str(background.path),
                "-i", str(voice.audio_path),
                "-vf",
                ("scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,{subtitle_filter}"),
            ]
        command += [
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast",
            "-tune", "stillimage", "-r", "30", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            "-metadata", f"title={title[:100]}", str(output_path),
        ]
        try:
            subprocess.run(
                command, check=True, capture_output=True, text=True,
                timeout=self.timeout_seconds, shell=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RenderError("FFmpeg failed or exceeded the render timeout.") from exc
        if not output_path.is_file() or output_path.stat().st_size < 10_000:
            raise RenderError("FFmpeg did not produce a valid MP4 file.")

        visual_assets = []
        if background is not None:
            visual_assets.append({
                "source_url": background.source_url,
                "license": background.license_name,
                "attribution": background.attribution,
                "rights_confirmed": background.rights_confirmed,
            })
        manifest = {
            "video": output_path.name, "format": "mp4", "width": 1080, "height": 1920,
            "fps": 30, "voice": voice.voice, "captions_timing": "estimated",
            "background": visual_assets[0] if visual_assets else None,
            "visual_assets": visual_assets,
        }
        manifest_path = output_dir / "production-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return RenderArtifact(output_path, manifest_path)
