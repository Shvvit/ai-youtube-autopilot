# Configuration

The project supports offline/test mode. All settings are read from environment variables; a local `.env` file is optional and must never be committed.

## OpenRouter

- `OPENROUTER_API_KEY`: optional API key.
- `OPENROUTER_BASE_URL`: defaults to `https://openrouter.ai/api/v1`.
- `OPENROUTER_MODEL`: defaults to `openrouter/free`.
- `OPENROUTER_HTTP_REFERER` and `OPENROUTER_APP_TITLE`: optional attribution headers.

Do not assume a model is permanently free or available. The model gateway sends the configured model as-is and must not silently fall back to paid models.

## Safety

- `AUTOPILOT_UPLOADS_ENABLED=false` by default.
- `AUTOPILOT_REQUIRE_APPROVAL=true` by default.
- `AUTOPILOT_MAX_DAILY_UPLOADS=2` is a ceiling, not a target.
- Keep OAuth credentials in the deployment secret manager.

## Future cloud integrations

Cloudflare and YouTube variables are placeholders for later phases. The initial scaffold does not deploy workers, store files in R2, or publish videos.
