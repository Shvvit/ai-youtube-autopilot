# Remote deployment

The supported first deployment target is a single cloud VM/container with durable disk. The
owner's PC is only a browser/control surface: model calls, research, TTS, downloads, FFmpeg,
FFprobe and YouTube API calls execute on the remote worker.

## Install

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev,service,voice,youtube]"
# Install FFmpeg and FFprobe in the worker image using the OS package manager.
cp .env.example .env
```

Set `OPENROUTER_API_KEY`, a randomly generated `AUTOPILOT_API_TOKEN` (at least 24 characters),
`AUTOPILOT_DATABASE_PATH`, and `AUTOPILOT_OUTPUT_DIR` in the platform's secret/configuration
store. Never bake secrets into an image or commit them.

## Start the service

```bash
autopilot-api
```

The service listens on port 8000. Put it behind HTTPS and a reverse proxy, restrict access
to the dashboard, and mount persistent storage at the configured database/output paths.
The factory assembles the OpenRouter, RSS, page-fetch, fact-check, storyboard, visual,
TTS, FFmpeg and quality components from environment settings.

The dashboard is served at `/`; authenticated API endpoints use a bearer token:
- `GET /api/jobs` and `GET /api/jobs/{id}`
- `GET /api/jobs/{id}/video` for authenticated draft preview
- `POST /api/jobs` with `{"language":"Polish"}`
- `POST /api/jobs/{id}/retry` for failed/paused jobs
- `POST /api/jobs/{id}/approve` and `POST /api/jobs/{id}/reject`
- `POST /api/jobs/{id}/publish` after approval
- `GET /api/analytics?days=28` for channel analytics
- `GET /health` for liveness (no configuration or secrets exposed)

A scheduler can trigger `POST /api/jobs` over HTTPS using the bearer token. No scheduler
runs automatically until configured in the hosting platform.

## YouTube

Install the `youtube` extra, complete Google OAuth outside the service, and provide authorized
user credential JSON as `YOUTUBE_CREDENTIALS_JSON` through a secret manager. The OAuth
credentials must include YouTube upload and Analytics read scopes. Keep
`AUTOPILOT_UPLOADS_ENABLED=false` until the channel owner explicitly enables it, and keep
`AUTOPILOT_REQUIRE_APPROVAL=true`. Uploads are private by default and limited by
`AUTOPILOT_MAX_DAILY_UPLOADS`. Re-authorize if credentials expire or are revoked.

## Free-tier reality and operations

No cloud provider guarantees an always-on free VM, unlimited model calls, TTS, storage, or
YouTube API quota. If a quota is exhausted, a job fails visibly; no paid fallback is selected.
Configure TLS, backups, log retention, disk limits, alerts, a process supervisor, and a restore
test before unattended operation. SQLite assumes a single worker instance and persistent disk;
do not scale horizontally without replacing it with a coordinated database and queue.
