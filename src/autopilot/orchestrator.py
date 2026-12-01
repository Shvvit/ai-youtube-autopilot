"""End-to-end topic-to-video orchestration; publishing remains a separate approved action."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from autopilot.agents.fact_check import FactCheckAgent
from autopilot.agents.research import ResearchAgent
from autopilot.agents.topics import TopicIdeaAgent
from autopilot.media.pipeline import ProductionPipeline
from autopilot.media.visuals import VisualAssetAgent


class NoResearchCandidates(RuntimeError):
    """Raised when no topic has usable research."""


class AutopilotOrchestrator:
    """Run topic discovery, research, fact checking, and draft video production."""

    def __init__(
        self, topic_agent: TopicIdeaAgent, research_agent: ResearchAgent,
        fact_checker: FactCheckAgent, production: ProductionPipeline,
        *, visual_agent: VisualAssetAgent | None = None,
    ) -> None:
        self.topic_agent = topic_agent
        self.research_agent = research_agent
        self.fact_checker = fact_checker
        self.production = production
        self.visual_agent = visual_agent

    async def run(self, output_dir: Path, *, language: str = "Polish") -> dict:
        output_dir.mkdir(parents=True, exist_ok=True)
        topics = await self.topic_agent.generate(count=8, language=language)
        (output_dir / "topics.json").write_text(
            json.dumps([{"idea": item.idea.model_dump(mode="json"), "score": item.score}
                        for item in topics], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        researched = await self.research_agent.research(topics)
        if not researched or not researched[0].articles:
            raise NoResearchCandidates("No candidate had retrievable news articles; job paused.")
        selected = researched[0]
        (output_dir / "research.json").write_text(
            json.dumps({
                "selected_topic": selected.candidate.idea.model_dump(mode="json"),
                "topic_score": selected.candidate.score,
                "evidence_score": selected.evidence_score,
                "final_score": selected.final_score,
                "articles": [asdict(article) for article in selected.articles],
            }, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        report = await self.fact_checker.check(selected)
        (output_dir / "fact-check.json").write_text(
            json.dumps({
                "topic": report.topic, "model": report.model,
                "assessments": [item.model_dump(mode="json") for item in report.assessments],
                "sources": [{"url": page.final_url, "title": page.title} for page in report.sources],
                "fetch_errors": list(report.fetch_errors),
            }, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        scene_assets = None
        if self.visual_agent is not None and self.production.storyboard_agent is not None:
            storyboard = await self.production.storyboard_agent.create(
                await self.production.script_agent.generate(report, language=language)
            )
            scene_assets = await self.visual_agent.select(storyboard)
        result = await self.production.produce(
            report, output_dir / "production", scene_assets=scene_assets, language=language
        )
        return {
            "topic": report.topic,
            "video_path": str(result.render.video_path),
            "manifest_path": str(result.render.manifest_path),
            "quality_passed": result.quality.passed if result.quality else None,
            "script_title": result.script.title,
        }
