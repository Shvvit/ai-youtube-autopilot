from autopilot.config import Settings


def test_safe_defaults_keep_uploads_disabled() -> None:
    settings = Settings(_env_file=None)
    assert settings.uploads_enabled is False
    assert settings.require_approval is True
    assert settings.max_daily_uploads == 2


def test_openrouter_is_optional() -> None:
    settings = Settings(_env_file=None)
    assert settings.openrouter_api_key is None
    assert settings.openrouter_model == "openrouter/free"


def test_worker_settings_are_loaded_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "AUTOPILOT_API_TOKEN=token-abcdefghijklmnopqrstuvwxyz\n"
        "AUTOPILOT_DATABASE_PATH=state/jobs.sqlite3\n"
        "AUTOPILOT_OUTPUT_DIR=state/output\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)

    assert settings.api_token.get_secret_value() == "token-abcdefghijklmnopqrstuvwxyz"
    assert settings.database_path == "state/jobs.sqlite3"
    assert settings.output_dir == "state/output"


def test_secret_settings_are_masked_in_repr():
    settings = Settings(
        _env_file=None,
        OPENROUTER_API_KEY="openrouter-secret-value",
        AUTOPILOT_API_TOKEN="api-token-secret-value",
        YOUTUBE_CREDENTIALS_JSON='{"refresh_token":"oauth-refresh-secret"}',
    )
    representation = repr(settings)

    assert "openrouter-secret-value" not in representation
    assert "api-token-secret-value" not in representation
    assert "oauth-refresh-secret" not in representation
