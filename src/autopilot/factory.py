"""Environment-driven production assembly for the remote API worker."""
from __future__ import annotations

import os
from pathlib import Path

from autopilot.agents.fact_check import FactCheckAgent
from autopilot.analytics import YouTubeAnalyticsReader
from autopilot.agents.research import ResearchAgent
from autopilot.agents.scripts import ScriptAgent
from autopilot.agents.storyboard import StoryboardAgent
from autopilot.agents.topics import TopicIdeaAgent
from autopilot.config import get_settings
from autopilot.jobs import SQLiteJobStore
from autopilot.media.pipeline import ProductionPipeline
from autopilot.media.quality import VideoQualityChecker
from autopilot.media.render import FFmpegRenderer
from autopilot.media.visuals import VisualAssetAgent
from autopilot.media.voice import EdgeTTSProvider
from autopilot.orchestrator import AutopilotOrchestrator
from autopilot.providers.news_rss import GoogleNewsRSSProvider
from autopilot.providers.openrouter import OpenRouterClient
from autopilot.providers.web_pages import WebPageFetcher
from autopilot.providers.wikimedia_commons import WikimediaCommonsProvider
from autopilot.publishing import YouTubePublisher
from autopilot.service import ServiceRuntime, create_app


def build_app():
    settings = get_settings()
    api_token = os.environ.get("AUTOPILOT_API_TOKEN", "")
    database_path = Path(os.environ.get("AUTOPILOT_DATABASE_PATH", "data/jobs.sqlite3"))
    output_root = Path(os.environ.get("AUTOPILOT_OUTPUT_DIR", "data/jobs"))
    output_root.mkdir(parents=True, exist_ok=True)

    llm = OpenRouterClient(settings)
    topic_agent = TopicIdeaAgent(llm)
    research_agent = ResearchAgent(GoogleNewsRSSProvider())
    fact_checker = FactCheckAgent(llm, WebPageFetcher())
    storyboard_agent = StoryboardAgent(llm)
    visual_agent = VisualAssetAgent(WikimediaCommonsProvider(), output_root / "assets")
    production = ProductionPipeline(
        ScriptAgent(llm), EdgeTTSProvider(), FFmpegRenderer(),
        storyboard_agent=storyboard_agent, quality_checker=VideoQualityChecker(),
        visual_agent=visual_agent,
    )
    orchestrator = AutopilotOrchestrator(
        topic_agent, research_agent, fact_checker, production,
    )
    runtime = ServiceRuntime(
        SQLiteJobStore(database_path), orchestrator, output_root, api_token,
    )
    publisher = YouTubePublisher(settings, database_path)
    analytics_reader = YouTubeAnalyticsReader(settings)
    return create_app(runtime, publisher=publisher, analytics_reader=analytics_reader)


app = build_app()


def run() -> None:
    try:
        import uvicorn
    except ImportError as exc:
        raise RuntimeError("Install the service extra: pip install -e '.[service]'.") from exc
    uvicorn.run("autopilot.factory:app", host="0.0.0.0", port=8000, reload=False)
