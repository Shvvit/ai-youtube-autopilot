"""Typed application settings with safe, offline-friendly defaults."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development", alias="AUTOPILOT_ENV")
    log_level: str = Field(default="INFO", alias="AUTOPILOT_LOG_LEVEL")
    uploads_enabled: bool = Field(default=False, alias="AUTOPILOT_UPLOADS_ENABLED")
    require_approval: bool = Field(default=True, alias="AUTOPILOT_REQUIRE_APPROVAL")
    max_daily_uploads: int = Field(default=2, ge=0, le=20, alias="AUTOPILOT_MAX_DAILY_UPLOADS")
    api_token: SecretStr | None = Field(default=None, alias="AUTOPILOT_API_TOKEN")
    database_path: str = Field(default="data/jobs.sqlite3", alias="AUTOPILOT_DATABASE_PATH")
    output_dir: str = Field(default="data/jobs", alias="AUTOPILOT_OUTPUT_DIR")

    openrouter_api_key: SecretStr | None = Field(default=None, alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL")
    openrouter_model: str = Field(default="openrouter/free", alias="OPENROUTER_MODEL")
    openrouter_fallback_models: str | None = Field(default=None, alias="OPENROUTER_FALLBACK_MODELS")
    openrouter_http_referer: str | None = Field(default=None, alias="OPENROUTER_HTTP_REFERER")
    openrouter_app_title: str = Field(default="AI YouTube Autopilot", alias="OPENROUTER_APP_TITLE")
    youtube_credentials_json: SecretStr | None = Field(default=None, alias="YOUTUBE_CREDENTIALS_JSON")


def get_settings() -> Settings:
    """Return a fresh settings object (useful for tests and short-lived jobs)."""
    return Settings()
