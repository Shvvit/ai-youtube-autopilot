"""End-to-end draft production orchestration for a remote worker."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from autopilot.agents.fact_check import FactCheckReport
from autopilot.agents.scripts import ScriptAgent, ShortScript
from autopilot.media.render import FFmpegRenderer, RenderArtifact, VisualAsset
from autopilot.media.voice import VoiceArtifact, VoiceProvider


@dataclass(frozen=True)
class ProductionResult:
    script: ShortScript
    voice: VoiceArtifact
    render: RenderArtifact


class ProductionPipeline:
    """Run evidence-gated script drafting, TTS, and vertical video rendering."""

    def __init__(
        self,
        script_agent: ScriptAgent,
        voice_provider: VoiceProvider,
        renderer: FFmpegRenderer,
    ) -> None:
        self.script_agent = script_agent
        self.voice_provider = voice_provider
        self.renderer = renderer

    async def produce(
        self,
        report: FactCheckReport,
        output_dir: Path,
        *,
        background: VisualAsset | None = None,
        language: str = "Polish",
    ) -> ProductionResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        script = await self.script_agent.generate(report, language=language)
        (output_dir / "script.json").write_text(
            json.dumps(script.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        voice = await self.voice_provider.synthesize(script, output_dir / "voice")
        render = self.renderer.render(
            voice,
            output_dir / "render",
            background=background,
            title=script.title,
        )
        return ProductionResult(script=script, voice=voice, render=render)
