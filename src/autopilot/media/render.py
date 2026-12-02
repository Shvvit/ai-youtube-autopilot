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
    """Create vertical MP4s with captions, a still background, or a scene sequence."""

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
        scene_assets: list[VisualAsset | None] | None = None,
        duration_seconds: float = 45,
        title: str = "AI YouTube Autopilot",
    ) -> RenderArtifact:
        if background is not None and scene_assets is not None:
            raise RenderError("Use either one background or a scene sequence, not both.")
        if not 25 <= duration_seconds <= 65:
            raise RenderError("Render duration must be between 25 and 65 seconds.")
        self._validate_asset(background)
        if scene_assets is not None:
            if not 2 <= len(scene_assets) <= 8:
                raise RenderError("A scene sequence must contain between 2 and 8 scenes.")
            for asset in scene_assets:
                self._validate_asset(asset)
        if not voice.audio_path.is_file() or not voice.captions_path.is_file():
            raise RenderError("Voice artifact is incomplete.")
        if voice.audio_path.stat().st_size < 1024:
            raise RenderError("Narration audio is unexpectedly small.")
        if shutil.which(self.ffmpeg_path) is None and not Path(self.ffmpeg_path).is_file():
            raise RenderError("FFmpeg is not installed on this worker.")

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "short.mp4"
        subtitle_filter = (
            f"subtitles='{self._filter_path(voice.captions_path)}':"
            "force_style='FontName=DejaVu Sans,FontSize=54,Bold=1,"
            "Outline=3,Shadow=1,Alignment=2,MarginV=190,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010'"
        )
        visual_assets = [asset for asset in (scene_assets or [background]) if asset is not None]

        if scene_assets is None:
            if background is None:
                command = [
                    self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=0x101820:s=1080x1920:r=30",
                    "-i", str(voice.audio_path), "-vf", subtitle_filter,
                ]
            else:
                command = [
                    self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                    "-loop", "1", "-framerate", "30", "-i", str(background.path),
                    "-i", str(voice.audio_path), "-vf",
                    ("scale=1080:1920:force_original_aspect_ratio=increase,"
                     f"crop=1080:1920,{subtitle_filter}"),
                ]
            command += ["-map", "0:v:0", "-map", "1:a:0"]
        else:
            transition_seconds = 0.35
            scene_duration = (
                duration_seconds + (len(scene_assets) - 1) * transition_seconds
            ) / len(scene_assets)
            command = [self.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y"]
            filters = []
            video_labels = []
            for index, asset in enumerate(scene_assets):
                if asset is None:
                    command += [
                        "-f", "lavfi", "-t", f"{scene_duration:.3f}", "-i",
                        "color=c=0x101820:s=1080x1920:r=30",
                    ]
                else:
                    command += [
                        "-loop", "1", "-framerate", "30", "-t",
                        f"{scene_duration:.3f}", "-i", str(asset.path),
                    ]
                label = f"scene{index}"
                zoom = (
                    "min(zoom+0.0007,1.10)"
                    if index % 2 == 0
                    else "if(eq(on,0),1.10,max(zoom-0.0007,1.0))"
                )
                x_expr = (
                    "iw/2-(iw/zoom/2)"
                    if index % 2 == 0
                    else "iw/2-(iw/zoom/2)+12*sin(on/45)"
                )
                filters.append(
                    f"[{index}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                    "crop=1080:1920,setsar=1,"
                    f"zoompan=z='{zoom}':x='{x_expr}':"
                    "y='ih/2-(ih/zoom/2)':"
                    f"d=1:s=1080x1920:fps=30,trim=duration={scene_duration:.3f},"
                    f"setpts=PTS-STARTPTS,fps=30,settb=AVTB,format=yuv420p[{label}]"
                )
                video_labels.append(f"[{label}]")

            current_label = video_labels[0]
            for index in range(1, len(video_labels)):
                next_label = f"xfade{index}"
                offset = index * (scene_duration - transition_seconds)
                filters.append(
                    f"{current_label}{video_labels[index]}"
                    f"xfade=transition=fade:duration={transition_seconds:.2f}:"
                    f"offset={offset:.3f}[{next_label}]"
                )
                current_label = f"[{next_label}]"

            audio_index = len(scene_assets)
            command += ["-i", str(voice.audio_path)]
            filters.append(f"{current_label}{subtitle_filter}[vout]")
            command += [
                "-filter_complex", ";".join(filters), "-map", "[vout]",
                "-map", f"{audio_index}:a:0",
            ]

        command += [
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
            "-r", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-af", f"apad=whole_dur={duration_seconds:.3f}",
            "-t", f"{duration_seconds:.3f}", "-movflags", "+faststart",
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

        manifest_assets = [{
            "source_url": asset.source_url, "license": asset.license_name,
            "attribution": asset.attribution, "rights_confirmed": asset.rights_confirmed,
        } for asset in visual_assets]
        manifest = {
            "video": output_path.name, "format": "mp4", "width": 1080, "height": 1920,
            "fps": 30, "voice": voice.voice, "captions_timing": "estimated",
            "background": manifest_assets[0] if len(manifest_assets) == 1 else None,
            "visual_assets": manifest_assets,
            "scene_count": len(scene_assets) if scene_assets is not None else 1,
        }
        manifest_path = output_dir / "production-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return RenderArtifact(output_path, manifest_path)
