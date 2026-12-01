# AI YouTube Autopilot

A cloud-first system for researching, producing, reviewing, and publishing original YouTube Shorts. The owner's PC is only a browser/control surface; inference, TTS, downloads, FFmpeg and FFprobe run on the configured remote worker.

## MVP capabilities in the repository

- AI topic ideation through OpenRouter, with a transparent deterministic ranking stage.
- Keyless Google News RSS discovery and bounded public HTML retrieval.
- Evidence-constrained fact checking: fetched-source URLs, exact quote validation, and a two-host corroboration gate.
- Short script and storyboard generation, constrained to verified claims and exact narration excerpts.
- Automatic Commons image discovery. The worker auto-selects only CC0/public-domain-labelled files; all other licenses are left out for human review. Metadata is retained in the production manifest.
- Optional Polish TTS, estimated SRT captions, multi-scene vertical FFmpeg rendering, and FFprobe technical quality gates.
- SQLite job persistence, authenticated FastAPI dashboard/API, approval/rejection/retry flow.
- Optional official YouTube Data API publishing with explicit approval, private-by-default uploads, and a daily quota limit.
- Read-only YouTube Analytics API endpoint for channel performance review.
- GitHub Actions CI for tests and lint.

See [the roadmap](docs/ROADMAP.md), [post-MVP hardening checklist](docs/POST_MVP_CHECKLIST.md), [architecture](docs/ARCHITECTURE.md), [deployment guide](docs/DEPLOYMENT.md), [visual asset policy](docs/VISUAL_ASSETS.md), and [configuration](docs/CONFIGURATION.md).

## Quick start — development

Requires Python 3.11+, FFmpeg and FFprobe for rendering.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev,service,voice]"
python -m pytest
```

Copy `.env.example` to `.env`. Set `OPENROUTER_API_KEY` and a randomly generated `AUTOPILOT_API_TOKEN` (at least 24 characters). Never commit `.env`.

Run the API on the remote worker:

```bash
autopilot-api
```

Or use the included Docker deployment template after copying `.env.example` to `.env` and setting the required secrets:

```bash
docker compose up --build -d
```

Open `http://localhost:8000` from the worker or, in a real deployment, the HTTPS URL behind a reverse proxy. The browser only controls jobs; it does not run models or render videos.

## YouTube publishing

Publishing is disabled by default. To enable it, install `python -m pip install -e ".[youtube]"`, complete Google OAuth outside the service, and provide authorized credential JSON through `YOUTUBE_CREDENTIALS_JSON`. Keep `AUTOPILOT_REQUIRE_APPROVAL=true`. The dashboard/API requires a separate explicit approval action before a private upload. Do not enable public uploads until the complete workflow has been reviewed on the target channel.

## Important limits

- This repository contains deployable application code and a worker entrypoint; it is **not deployed or running in a cloud account yet**.
- A remote VM/container with durable disk, HTTPS, FFmpeg/FFprobe and secrets is required. Free hosting is not guaranteed to be always-on or unlimited.
- OpenRouter free model availability, Edge TTS availability/terms, Wikimedia metadata and YouTube API quotas can change. There is no automatic paid fallback.
- CC0/public-domain metadata is a conservative selection filter, not a legal guarantee. Check source records and applicable laws.
- Captions use estimated timing, not word-level speech alignment. The technical checker does not judge whether a video is interesting, factually perfect, or perceptually polished.
- The initial state store is SQLite on a persistent worker volume, not Cloudflare D1/R2. Backups and multi-instance coordination must be configured before scaling.

## Security

- Keep API keys, OAuth JSON, refresh tokens and service credentials in a deployment secret manager.
- Use HTTPS and a strong random `AUTOPILOT_API_TOKEN`; restrict dashboard network access.
- The public-page fetcher has URL, redirect, timeout, response-size and public-IP checks. Production still requires network-level egress restrictions.
- Uploads are disabled by default, require approval, and are quota-limited.
- Never expose the worker filesystem or the SQLite database to the public internet.

## License

MIT. See [LICENSE](LICENSE).
