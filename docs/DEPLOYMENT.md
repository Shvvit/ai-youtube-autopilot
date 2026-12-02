# Remote deployment

## GitHub Actions cloud production (free for this public repository)

The repository includes `.github/workflows/create-short.yml`. It runs a single production
job on a standard GitHub-hosted Ubuntu runner. For public repositories, standard runners are
free; the `ubuntu-24.04` runner currently provides 4 vCPU and 16 GB RAM. This is an
ephemeral machine, not an always-on server. The runner is destroyed after the job finishes.

The workflow can be started manually from **Actions → Create YouTube Short → Run workflow**,
or runs on demand when manually dispatched. The daily schedule is currently disabled. It installs FFmpeg, starts the local API only inside the
temporary runner, submits one job, waits for the draft, and uploads the MP4 plus research
reports as a seven-day Actions artifact. It does not publish to YouTube.

### Required setup

1. Open the repository's **Settings → Secrets and variables → Actions**.
2. Add repository secret `OPENROUTER_API_KEY` with your OpenRouter key.
3. Optionally add `AUTOPILOT_API_TOKEN`; if omitted, the workflow creates a temporary
   random token for that run.
4. Keep the repository public to retain free standard hosted-runner usage.
5. Open **Actions → Create YouTube Short → Run workflow** and choose the language.

The workflow pins the model selector to `openrouter/free`, does not configure a paid fallback,
and keeps YouTube uploads disabled and approval required. OpenRouter still requires an API
account/key; free model availability, rate limits and provider capacity can change. If no
free model is available, the job should fail rather than switch to a paid model.

### Important limitations

- GitHub Actions is a job runner, not a persistent web host. The API/dashboard exists only
  while a workflow is running; it is not continuously reachable from a phone or PC.
- The SQLite database and generated files live on the temporary runner. The workflow saves
  the draft and reports as an Actions artifact for seven days, but does not provide a
  permanent database or media library.
- GitHub Free includes limited artifact storage (shared with GitHub Packages). Delete old
  artifacts or reduce retention if storage fills.
- Scheduled workflows can be delayed by GitHub load and are not an exact-time guarantee.
- Scheduled production is currently disabled; re-enable it only after quota and quality checks are approved.
- One workflow run creates one draft. It never approves or uploads a video automatically.

## Persistent VM/container deployment

The alternative deployment is a single cloud VM/container with durable disk. The owner's PC
is only a browser/control surface: model calls, research, TTS, downloads, FFmpeg, FFprobe and
YouTube API calls execute on the remote worker.

### Install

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

### Start the service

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
For persistent deployment, configure TLS, backups, log retention, disk limits, alerts, a
process supervisor, and a restore test before unattended operation. SQLite assumes a single
worker instance and persistent disk; do not scale horizontally without replacing it with a
coordinated database and queue.
