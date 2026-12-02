# Research Agent

The Research Agent accepts the ranked ideas from the Topic Idea Agent, searches each title through Google News RSS, and returns a combined ranking with source links.

## Current behavior

- Searches each candidate separately, with bounded concurrency (2 requests at a time by default).
- Requests up to 5 RSS articles per topic.
- Records title, URL, publisher/source, publication date, and summary.
- Calculates an evidence score from article volume (40%), publisher diversity (35%), and freshness (25%).
- Combines the original editorial score (65%) with the evidence score (35%).
- Returns all candidate results in descending final-score order.

## Important limitations

- RSS coverage is not comprehensive web search and is not YouTube trend analytics.
- The number of articles is not proof of audience demand or factual truth.
- Search snippets and RSS metadata are untrusted leads. A later Fact Checker must open primary sources, compare claims, and record citations before scripting.
- Google News RSS is tried first; Bing News RSS is used as a fallback or merged source when needed. Neither endpoint is a guaranteed SLA. Network failures are recorded; no articles or facts are fabricated.
- The agent does not publish, download media, or execute page content.

## Example

```python
import asyncio

from autopilot.agents.research import ResearchAgent
from autopilot.agents.topics import TopicIdeaAgent
from autopilot.config import get_settings
from autopilot.providers.news_rss import GoogleNewsRSSProvider
from autopilot.providers.openrouter import OpenRouterClient

async def main():
    ideas = await TopicIdeaAgent(OpenRouterClient(get_settings())).generate(count=20)
    ranked = await ResearchAgent(GoogleNewsRSSProvider()).research(ideas)
    for result in ranked:
        print(result.final_score, result.candidate.idea.title)
        for article in result.articles:
            print("  ", article.source, article.url)

asyncio.run(main())
```

This example makes one OpenRouter generation request and at least one RSS search request per idea; Bing may be queried as a fallback. Check provider terms, quotas, and availability before deployment.
