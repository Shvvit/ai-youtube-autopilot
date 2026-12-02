"""Evidence-gated draft production orchestration for a remote worker."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from autopilot.agents.fact_check import FactCheckReport
from autopilot.agents.scripts import ScriptAgent, ShortScript
from autopilot.agents.storyboard import Storyboard, StoryboardAgent
from autopilot.media.quality import QualityReport, VideoQualityChecker
from autopilot.media.render import FFmpegRenderer, RenderArtifact, VisualAsset
from autopilot.media.voice import VoiceArtifact, VoiceProvider
from autopilot.media.visuals import VisualAssetAgent


@dataclass(frozen=True)
class ProductionResult:
    script: ShortScript
    voice: VoiceArtifact
    render: RenderArtifact
    storyboard: Storyboard | None = None
    quality: QualityReport | None = None


class ProductionPipeline:
    """Run evidence-gated script, optional storyboard, TTS, render, and quality stages."""

    def __init__(
        self,
        script_agent: ScriptAgent,
        voice_provider: VoiceProvider,
        renderer: FFmpegRenderer,
        *,
        storyboard_agent: StoryboardAgent | None = None,
        quality_checker: VideoQualityChecker | None = None,
        visual_agent: VisualAssetAgent | None = None,
    ) -> None:
        self.script_agent = script_agent
        self.voice_provider = voice_provider
        self.renderer = renderer
        self.storyboard_agent = storyboard_agent
        self.quality_checker = quality_checker
        self.visual_agent = visual_agent

    async def produce(
        self,
        report: FactCheckReport,
        output_dir: Path,
        *,
        background: VisualAsset | None = None,
        scene_assets: list[VisualAsset | None] | None = None,
        language: str = "Polish",
    ) -> ProductionResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        script = await self.script_agent.generate(report, language=language)
        (output_dir / "script.json").write_text(
            json.dumps(script.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        storyboard = None
        if self.storyboard_agent is not None:
            storyboard = await self.storyboard_agent.create(script)
            (output_dir / "storyboard.json").write_text(
                json.dumps(storyboard.model_dump(mode="json"), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if storyboard is not None:
            if self.visual_agent is None:
                raise ValueError("Visual asset selection is required when a storyboard is enabled.")
            if scene_assets is None:
                scene_assets = await self.visual_agent.select(storyboard, output_dir / "assets")
            if len(scene_assets) != len(storyboard.scenes):
                raise ValueError("Scene asset count must match the generated storyboard.")
            missing_scenes = [
                scene.scene_number
                for scene, asset in zip(storyboard.scenes, scene_assets)
                if asset is None
            ]
            if missing_scenes:
                raise ValueError(
                    "Cannot render a visually incomplete Short; no licensed visual asset "
                    f"was found for scene(s): {missing_scenes}."
                )
        if scene_assets is not None:
            if storyboard is None:
                raise ValueError("Scene assets require an enabled storyboard agent.")
            if len(scene_assets) != len(storyboard.scenes):
                raise ValueError("Scene asset count must match the generated storyboard.")
            if background is not None:
                raise ValueError("Choose either a single background or scene assets.")

        voice = await self.voice_provider.synthesize(
            script, output_dir / "voice", language=language
        )
        render = self.renderer.render(
            voice, output_dir / "render", background=background,
            scene_assets=scene_assets, duration_seconds=max(30.0, voice.duration_seconds),
            title=script.title,
        )
        quality = None
        if self.quality_checker is not None:
            quality = self.quality_checker.check(
                render.video_path, captions_path=voice.captions_path,
                manifest_path=render.manifest_path,
                expected_min_seconds=25,
                expected_max_seconds=65,
            )
        return ProductionResult(
            script=script, voice=voice, render=render, storyboard=storyboard, quality=quality
        )
