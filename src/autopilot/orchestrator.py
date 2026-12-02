""""End-to-end topic-to-video orchestration; publishing remains a separate approved action."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from autopilot.agents.fact_check import FactCheckAgent, FactCheckReport, page_url_host
from autopilot.agents.research import ResearchAgent
from autopilot.agents.topics import TopicIdeaAgent
from autopilot.media.pipeline import ProductionPipeline
from autopilot.providers.openrouter import OpenRouterError


class NoResearchCandidates(RuntimeError):
    """Raised when no topic has usable research."""


class NoVerifiedClaims(RuntimeError):
    """Raised when researched topics do not yield citation-verified claims."""


def _report_payload(report: FactCheckReport) -> dict:
    return {
        "topic": report.topic,
        "model": report.model,
        "assessments": [item.model_dump(mode="json") for item in report.assessments],
        "sources": [
            {
                "url": page.final_url,
                "title": page.title,
                "host": page_url_host(page.final_url),
                "text_characters": len(page.text),
            }
            for page in report.sources
        ],
        "fetch_errors": list(report.fetch_errors),
        "citation_rejections": list(report.citation_rejections),
        "diagnostics": {
            "fetched_source_count": len(report.sources),
            "assessment_count": len(report.assessments),
            "supported_claim_count": sum(
                item.status == "supported" for item in report.assessments
            ),
            "insufficient_claim_count": sum(
                item.status == "insufficient_evidence" for item in report.assessments
            ),
            "valid_citation_count": sum(
                len(item.citations) for item in report.assessments
            ),
            "rejected_citation_count": len(report.citation_rejections),
        },
    }


def _has_verified_claim(report: FactCheckReport) -> bool:
    for assessment in report.assessments:
        if assessment.status != "supported":
            continue
        hosts = {
            page_url_host(citation.source_url)
            for citation in assessment.citations
            if page_url_host(citation.source_url)
        }
        if len(hosts) >= 2:
            return True
    return False


class AutopilotOrchestrator:
    """Run topic discovery, research, fact checking, and draft video production."""

    def __init__(
        self, topic_agent: TopicIdeaAgent, research_agent: ResearchAgent,
        fact_checker: FactCheckAgent, production: ProductionPipeline,
        *, max_fact_check_candidates: int = 1,
    ) -> None:
        if max_fact_check_candidates < 1:
            raise ValueError("max_fact_check_candidates must be at least 1")
        self.max_fact_check_candidates = max_fact_check_candidates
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
        research_language, research_country = (
            ("en", "US") if language == "English" else ("pl", "PL")
        )
        researched = await self.research_agent.research(
            topics, language=research_language, country=research_country
        )
        research_attempts = [
            {
                "topic": item.candidate.idea.title,
                "article_count": len(item.articles),
                "search_error": item.search_error,
            }
            for item in researched
        ]
        (output_dir / "research-attempts.json").write_text(
            json.dumps(research_attempts, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if not researched:
            raise NoResearchCandidates("Research returned no candidates; job paused.")

        candidates = [item for item in researched if item.articles]
        if not candidates:
            errors = [item.search_error for item in researched if item.search_error]
            detail = "; ".join(errors[:3]) or "RSS returned no articles."
            raise NoResearchCandidates(
                f"No candidate had retrievable news articles after {len(researched)} "
                f"topic searches; {detail} See research-attempts.json."
            )

        attempts: list[dict] = []
        selected = None
        report = None
        # A weakly sourced top topic should not prevent a better-supported idea
        # from being used. Bound retries to keep free-tier usage predictable.
        for index, candidate in enumerate(candidates[:self.max_fact_check_candidates], start=1):
            try:
                candidate_report = await self.fact_checker.check(candidate)
            except (OpenRouterError, ValueError) as exc:
                # Free-model routing can return transient empty or malformed
                # completions. Record the failure and try another researched
                # topic rather than aborting the whole production run.
                attempts.append({
                    "attempt": index,
                    "topic": candidate.candidate.idea.title,
                    "source_count": 0,
                    "supported_claim_count": 0,
                    "fetch_errors": [],
                    "citation_rejections": [],
                    "verified": False,
                    "error": f"{type(exc).__name__}: {exc}",
                })
                (output_dir / f"fact-check-attempt-{index}.json").write_text(
                    json.dumps({
                        "topic": candidate.candidate.idea.title,
                        "model": "request-failed",
                        "assessments": [],
                        "sources": [],
                        "fetch_errors": [],
                        "citation_rejections": [],
                        "error": f"{type(exc).__name__}: {exc}",
                    }, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                continue
            payload = _report_payload(candidate_report)
            supported_count = sum(item.status == "supported" for item in candidate_report.assessments)
            attempts.append({
                "attempt": index,
                "topic": candidate_report.topic,
                "source_count": len(candidate_report.sources),
                "supported_claim_count": supported_count,
                "fetch_errors": list(candidate_report.fetch_errors),
                "citation_rejections": list(candidate_report.citation_rejections),
                "diagnostics": payload["diagnostics"],
                "verified": _has_verified_claim(candidate_report),
            })
            (output_dir / f"fact-check-attempt-{index}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if _has_verified_claim(candidate_report):
                selected, report = candidate, candidate_report
                break

        (output_dir / "fact-check-attempts.json").write_text(
            json.dumps(attempts, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if selected is None or report is None:
            raise NoVerifiedClaims(
                "No supported claims with two independent, validated source hosts "
                f"after checking {len(attempts)} candidate topic(s); see fact-check-attempts.json."
            )

        (output_dir / "research.json").write_text(
            json.dumps({
                "selected_topic": selected.candidate.idea.model_dump(mode="json"),
                "topic_score": selected.candidate.score,
                "evidence_score": selected.evidence_score,
                "final_score": selected.final_score,
                "articles": [asdict(article) for article in selected.articles],
            }, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        (output_dir / "fact-check.json").write_text(
            json.dumps(_report_payload(report), ensure_ascii=False, indent=2), encoding="utf-8"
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
