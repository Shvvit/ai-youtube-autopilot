# Remote deployment

The service is designed to run on a cloud VM/container with persistent storage. The owner's
PC is only a browser/control surface: Python orchestration, model API calls, TTS, FFmpeg and
FFprobe all run on the remote worker.

## Install

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev,service,voice]"
# Install FFmpeg and FFprobe in the worker image using the OS package manager.
cp .env.example .env
```

Set `OPENROUTER_API_KEY`, `AUTOPILOT_API_TOKEN` (at least 24 random characters),
`AUTOPILOT_DATABASE_PATH`, `AUTOPILOT_OUTPUT_DIR`, and optionally voice/model settings
in the platform's secret manager. Never bake secrets into an image or commit them.

## Run

The API factory is intentionally dependency-injected. A deployment entrypoint must build
the configured OpenRouter, RSS, page-fetch, fact-check, TTS, FFmpeg, and quality components,
then call `create_app(ServiceRuntime(...))`. Start Uvicorn behind HTTPS/reverse proxy.
Mount durable storage for SQLite and output files. Do not expose the worker's filesystem.

The dashboard is served at `/`; authenticated API endpoints use a bearer token:
- `GET /api/jobs`
- `POST /api/jobs` with `{"language":"Polish"}`
- `POST /api/jobs/{id}/approve`
- `POST /api/jobs/{id}/reject`
- `POST /api/jobs/{id}/publish` (only when an approved job and publisher are configured)

`GET /health` is a liveness check and does not expose configuration.

## YouTube

Install `.[youtube]`, complete Google OAuth outside the service, and provide the authorized
user credential JSON as `YOUTUBE_CREDENTIALS_JSON` through a secret manager. Enable uploads
only after reviewing quota, privacy and channel settings. The publisher uses the official
YouTube Data API, a local daily quota ledger, and private uploads by default. Refresh-token
expiry/revocation requires re-authorization; there is no automatic public-upload fallback.

## Free-tier reality

No cloud provider guarantees an always-on free VM, unlimited model calls, TTS, storage, or
YouTube API quota. If a quota is exhausted, the job should pause/fail visibly; do not silently
switch to paid providers. For unattended operation, configure backups, TLS, log retention,
disk limits, alerts, and a process supervisor.
