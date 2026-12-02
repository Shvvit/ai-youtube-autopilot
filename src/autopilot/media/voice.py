"""Optional speech synthesis adapter for cloud workers."""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol

from autopilot.agents.scripts import ShortScript
from autopilot.media.captions import build_captions, write_srt


class VoiceProvider(Protocol):
    async def synthesize(
        self, script: ShortScript, output_dir: Path, *, language: str = "Polish"
    ) -> VoiceArtifact: ...


@dataclass(frozen=True)
class VoiceArtifact:
    audio_path: Path
    captions_path: Path
    voice: str
    estimated_duration_seconds: int
    duration_seconds: float
    timing_is_estimated: bool = False


class VoiceGenerationError(RuntimeError):
    """Raised when speech synthesis cannot produce a usable audio file."""


class EdgeTTSProvider:
    """Generate Polish or English narration using the optional edge-tts package.

    This uses Microsoft's Edge online speech service through an unofficial client.
    Availability, quotas, and terms can change; it is not an SLA-backed free API.
    """

    SUPPORTED_VOICES: ClassVar[set[str]] = {
        "pl-PL-ZofiaNeural", "pl-PL-MarekNeural",
        "en-US-AriaNeural", "en-US-GuyNeural",
    }
    DEFAULT_VOICES: ClassVar[dict[str, str]] = {
        "Polish": "pl-PL-ZofiaNeural",
        "English": "en-US-AriaNeural",
    }

    def __init__(self, voice: str | None = None, rate: str = "+0%") -> None:
        if voice is not None and voice not in self.SUPPORTED_VOICES:
            raise ValueError(f"Unsupported voice: {voice}")
        if rate not in {"-10%", "-5%", "+0%", "+5%", "+10%"}:
            raise ValueError("Voice rate must be one of the supported fixed presets.")
        self.voice = voice
        self.rate = rate

    async def synthesize(
        self, script: ShortScript, output_dir: Path, *, language: str = "Polish"
    ) -> VoiceArtifact:
        voice = self.voice or self.DEFAULT_VOICES.get(language)
        if voice is None:
            raise VoiceGenerationError(
                f"No default Edge TTS voice is configured for language: {language}."
            )
        try:
            import edge_tts
        except ImportError as exc:
            raise VoiceGenerationError(
                "Install the optional voice dependency with: pip install -e '.[voice]'"
            ) from exc

        output_dir.mkdir(parents=True, exist_ok=True)
        audio_path = output_dir / "narration.mp3"
        captions_path = output_dir / "captions.srt"
        narration = " ".join(part.strip() for part in (script.hook, script.narration, script.closing) if part.strip())
        if not narration:
            raise VoiceGenerationError("The script contains no narration text.")
        try:
            communicate = edge_tts.Communicate(narration, voice, rate=self.rate)
            await asyncio.wait_for(communicate.save(str(audio_path)), timeout=180)
            if not audio_path.is_file() or audio_path.stat().st_size < 1024:
                raise VoiceGenerationError("Speech service returned an empty or invalid audio file.")
            if shutil.which("ffprobe") is None:
                raise VoiceGenerationError("ffprobe is required to measure the generated narration.")
            probe = await asyncio.to_thread(
                subprocess.run,
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "json", str(audio_path)],
                check=True, capture_output=True, text=True, timeout=30, shell=False,
            )
            duration = float(json.loads(probe.stdout)["format"]["duration"])
            if not 0 < duration <= 65:
                raise VoiceGenerationError("Generated narration duration is outside the supported 0–65 second range.")
            minimum_speech_duration = max(10.0, script.estimated_seconds * 0.5)
            if duration < minimum_speech_duration:
                raise VoiceGenerationError(
                    "Generated narration is much shorter than the script estimate; "
                    "refusing to render a Short with excessive silence."
                )
            captions = build_captions(narration, duration)
            write_srt(captions, captions_path)
        except Exception as exc:
            if isinstance(exc, VoiceGenerationError):
                raise
            raise VoiceGenerationError("Speech synthesis failed or timed out.") from exc
        return VoiceArtifact(
            audio_path=audio_path,
            captions_path=captions_path,
            voice=voice,
            estimated_duration_seconds=script.estimated_seconds,
            duration_seconds=duration,
            timing_is_estimated=True,
        )
