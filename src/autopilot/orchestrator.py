"""End-to-end topic-to-video orchestration; publishing remains a separate approved action."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from autopilot.agents.fact_check import FactCheckAgent
from autopilot.agents.research import ResearchAgent
from autopilot.agents.topics import TopicIdeaAgent
from autopilot.media.pipeline import ProductionPipeline


class NoResearchCandidates(RuntimeError):
    """Raised when no topic has usable research."""


class AutopilotOrchestrator:
    """Run topic discovery, research, fact checking, and draft video production."""

    def __init__(
        self, topic_agent: TopicIdeaAgent, research_agent: ResearchAgent,
        fact_checker: FactCheckAgent, production: ProductionPipeline,
    ) -> None:
        self.topic_agent = topic_agent
        self.research_agent = research_agent
        self.fact_checker = fact_checker
        self.production = production

    async def run(self, output_dir: Path, *, language: str = "Polish") -> dict:
        output_dir.mkdir(parents=True, exist_ok=True)
        topics = await self.topic_agent.generate(count=8, language=language)
        (output_dir / "topics.json").write_text(
            json.dumps([{"idea": item.idea.model_dump(mode="json"), "score": item.score}
                        for item in topics], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        researched = await self.research_agent.research(topics)
        if not researched:
            raise NoResearchCandidates("Research returned no candidates; job paused.")
        selected = next((item for item in researched if item.articles), None)
        if selected is None:
            raise NoResearchCandidates("No candidate had retrievable news articles; job paused.")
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
        result = await self.production.produce(report, output_dir / "production", language=language)
        if result.quality is None or not result.quality.passed:
            raise RuntimeError("Technical quality gate did not pass; draft cannot enter approval queue.")
        return {
            "topic": report.topic,
            "video_path": str(result.render.video_path),
            "manifest_path": str(result.render.manifest_path),
            "quality_passed": result.quality.passed if result.quality else None,
            "script_title": result.script.title,
            "source_urls": [page.final_url for page in report.sources],
        }
