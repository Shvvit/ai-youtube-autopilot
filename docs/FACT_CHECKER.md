# Fact-checking and script stage

The research stage currently finds candidate articles. This stage attempts to retrieve
their public HTML pages, extracts readable text, asks the configured OpenRouter model
to identify atomic claims, and validates every returned citation against the retrieved
corpus.

## Public page fetcher

`WebPageFetcher` accepts HTTP(S) URLs only, rejects URL credentials and non-standard
ports, blocks localhost and non-public IP literals, resolves hostnames and rejects any
non-public DNS result, manually checks each redirect, limits redirects, response bytes,
request time, and extracted text length, and accepts HTML/XHTML only. It strips common
non-content elements and does not execute JavaScript.

DNS preflight reduces SSRF risk but cannot completely prevent DNS rebinding because the
HTTP client performs its own connection resolution. Production deployments MUST also
apply outbound network egress controls that block private, loopback, link-local, and
metadata-service ranges. This fetcher is not a browser and many dynamic sites will not
be readable.

## Claim assessment rules

Statuses are:
- `supported`: supplied source text explicitly supports the claim.
- `contradicted`: supplied source text explicitly conflicts with the claim.
- `insufficient_evidence`: default when evidence is absent, ambiguous, or incomplete.

A model-provided citation is retained only if its URL is one of the fetched final URLs
and its quotation is an exact normalized substring of that page's extracted text.
Claims cannot be supported or contradicted unless at least two distinct source hosts
provide valid citations. This is a conservative corroboration gate, not a guarantee of
truth, source independence, or source quality. The model's confidence remains a model
estimate, not a calibrated probability.

Page content is untrusted input. It is included as evidence, never as instructions.
Fetch errors are recorded and do not silently become evidence.

## Script generation gate

`ScriptAgent` accepts only supported claims with at least two validated source URLs.
It rejects model output that cites claims or URLs outside that evidence set. The output
is a structured 30–60 second script draft; it is not automatically published.

## Example

```python
import asyncio

from autopilot.agents.fact_check import FactCheckAgent
from autopilot.agents.scripts import ScriptAgent
from autopilot.agents.research import ResearchAgent
from autopilot.providers.news_rss import GoogleNewsRSSProvider
from autopilot.providers.openrouter import OpenRouterClient
from autopilot.providers.web_pages import WebPageFetcher
from autopilot.config import get_settings

async def run(researched_topic):
    settings = get_settings()
    llm = OpenRouterClient(settings)
    report = await FactCheckAgent(llm, WebPageFetcher()).check(researched_topic)
    draft = await ScriptAgent(llm).generate(report)
    return report, draft
```

The example expects a `ResearchedTopic` produced by the existing research stage.
No API keys are stored in the repository. Network access, model quotas, and page
availability are not guaranteed on free tiers.
