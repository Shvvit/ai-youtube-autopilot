# AI YouTube Autopilot

A cloud-first, human-supervised system for researching, producing, reviewing, and publishing original YouTube Shorts.

## Design goals

- **Cloud-first:** the owner's PC is a control surface only; no local model inference or video rendering is required.
- **Free-first:** prefer free/open-source software and free API tiers. Quotas and availability are never assumed to be unlimited.
- **Human-supervised:** generated videos require approval before upload by default.
- **Modular:** model providers, renderers, storage, and publishing integrations can be replaced independently.
- **Safe by default:** secrets stay out of Git; uploads are rate-limited and explicitly enabled.

## Project status

**Phase: topic ideation + first research adapter.** The repository now includes a model-based topic ideation agent and a Google News RSS research adapter with transparent evidence scoring. It is still not an autonomous video production or publishing service. See [the roadmap](docs/ROADMAP.md), [topic pipeline](docs/TOPIC_PIPELINE.md), and [Research Agent](docs/RESEARCH_AGENT.md).

## Planned pipeline

1. Discover candidate topics from permitted public sources.
2. Score ideas for audience interest, originality, factual confidence, and production feasibility.
3. Draft a short script with source notes.
4. Generate narration and visual assets using configured providers.
5. Render a vertical video in a cloud worker.
6. Run technical, factual, rights, and originality checks.
7. Request human approval.
8. Upload through the official YouTube API only when explicitly enabled.
9. Read channel analytics and inform future ideas.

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

Copy `.env.example` to `.env` and add an OpenRouter key only if testing the optional API integration. Never commit `.env`.

## Security

- Never commit API keys, OAuth client secrets, refresh tokens, cookies, or service credentials.
- Keep real credentials in deployment secrets / environment variables.
- Public repository contents must contain placeholders only.
- Uploading is disabled by default until OAuth is configured and publishing is explicitly enabled.
- Review licensing and usage terms for every generated or downloaded asset.

## License

MIT. See [LICENSE](LICENSE).
