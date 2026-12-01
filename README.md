# AI YouTube Autopilot

A cloud-first, human-supervised system for researching, producing, reviewing, and publishing original YouTube Shorts.

## Design goals

- **Cloud-first:** the owner's PC is a control surface only; no local model inference or video rendering is required.
- **Free-first:** prefer free/open-source software and free API tiers. Quotas and availability are never assumed to be unlimited.
- **Human-supervised:** generated videos require approval before upload by default.
- **Modular:** model providers, renderers, storage, and publishing integrations can be replaced independently.
- **Safe by default:** secrets stay out of Git; uploads are rate-limited and explicitly enabled.

## Project status

**Implemented foundation:** topic ideation, Google News RSS research, bounded public HTML retrieval, citation-validated claim assessment, evidence-gated Shorts script drafting, optional Polish TTS, SRT caption generation, and an FFmpeg vertical-video renderer. The production pipeline can create a local draft package on a configured worker. This is not a deployed autonomous service and does not upload to YouTube. Fact-check output is only as reliable as retrieved sources and model assessment; it is not a guarantee of truth.

See [the roadmap](docs/ROADMAP.md), [topic pipeline](docs/TOPIC_PIPELINE.md), [Research Agent](docs/RESEARCH_AGENT.md), [Fact-checker](docs/FACT_CHECKER.md), and [media pipeline](docs/MEDIA_PIPELINE.md).

## Planned pipeline

1. Discover candidate topics from permitted public sources.
2. Score ideas for audience interest, originality, factual confidence, and production feasibility.
3. Research sources and assess claims against retrieved page text with validated quotations.
4. Draft a short script using only claims that pass the evidence gate.
5. Generate narration and estimated-timing captions.
6. Render a vertical draft in a remote worker.
7. Run technical, factual, rights, and originality checks.
8. Request human approval.
9. Upload through the official YouTube API only when explicitly enabled.
10. Read channel analytics and inform future ideas.

## Planned architecture

- **Control plane:** Cloudflare Workers / API and a web dashboard.
- **Orchestration:** lightweight Python service and scheduled jobs.
- **LLM gateway:** OpenRouter-compatible provider interface.
- **State:** Cloudflare D1 (SQLite for local tests).
- **Assets:** Cloudflare R2.
- **Rendering:** replaceable remote worker; GitHub Actions may be used for CI and small scheduled tasks, not assumed to be an unlimited render farm.
- **Publishing:** YouTube Data API with OAuth and explicit upload approval.

These are target integrations until implemented and tested. Free tiers can change, impose quotas, require payment details, or suspend idle workloads.

## Quick start (development)

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

For optional Polish speech synthesis, install `python -m pip install -e ".[voice]"`. The Edge TTS adapter uses an unofficial online client and is not guaranteed to remain free or available. FFmpeg must be installed on the remote render worker.

Copy `.env.example` to `.env` and add an OpenRouter key only if testing the optional API integration. Never commit `.env`.

## Security

- Never commit API keys, OAuth client secrets, refresh tokens, cookies, or service credentials.
- Keep real credentials in deployment secrets / environment variables.
- Public repository contents must contain placeholders only.
- Uploading is disabled by default until OAuth is configured and publishing is explicitly enabled.
- The web page fetcher limits URLs, redirects, time, response size, and content type. Production still requires network-level egress restrictions against private and metadata IP ranges.
- Visual assets require explicit rights metadata and attribution before rendering; this is a metadata check, not an automatic copyright determination.
- Voice and rendering run on a configured worker, not on the owner's PC.

## License

MIT. See [LICENSE](LICENSE).
