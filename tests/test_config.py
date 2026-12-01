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
