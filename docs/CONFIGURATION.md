# Configuration

All settings are read from environment variables; a local `.env` file is optional and must
never be committed.

## OpenRouter

- `OPENROUTER_API_KEY`: API key for model calls.
- `OPENROUTER_BASE_URL`: defaults to `https://openrouter.ai/api/v1`.
- `OPENROUTER_MODEL`: defaults to `openrouter/free`.
- `OPENROUTER_FALLBACK_MODELS`: optional comma-separated free model IDs; only the first two valid `:free` fallbacks are used.
- `OPENROUTER_HTTP_REFERER` and `OPENROUTER_APP_TITLE`: optional attribution headers.

Only `openrouter/free` or model IDs ending in `:free` are accepted. Paid model IDs are
blocked before a request is sent. Each model request tries at most three free model IDs, and
an HTTP 429 stops immediately without rotating providers. Availability and free-tier quotas
can change.

## Remote service

- `AUTOPILOT_API_TOKEN`: required bearer token, minimum 24 characters.
- `AUTOPILOT_DATABASE_PATH`: SQLite database path; default `data/jobs.sqlite3`.
- `AUTOPILOT_OUTPUT_DIR`: job artifacts root; default `data/jobs`.
- `AUTOPILOT_ENV` and `AUTOPILOT_LOG_LEVEL`: environment/logging metadata.

## YouTube

- `YOUTUBE_CREDENTIALS_JSON`: authorized OAuth user credential JSON, stored as a secret.
- `AUTOPILOT_UPLOADS_ENABLED=false`: uploads disabled by default.
- `AUTOPILOT_REQUIRE_APPROVAL=true`: explicit human approval required.
- `AUTOPILOT_MAX_DAILY_UPLOADS=2`: maximum upload count, not a target.

When both publishing and analytics are enabled, OAuth credentials need YouTube upload and
Analytics read scopes. The analytics adapter itself requests read-only scopes. Re-authorize if
access is expired or revoked. Never place the JSON in the repository.

## Optional packages

- `.[service]`: FastAPI and Uvicorn.
- `.[voice]`: Edge TTS client (unofficial online integration).
- `.[youtube]`: official Google API client dependencies.
- `.[dev]`: pytest, pytest-cov and Ruff.
