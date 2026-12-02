"""Approval-gated YouTube publishing adapter (optional dependency)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import sqlite3

from autopilot.config import Settings


class PublishingDisabled(RuntimeError):
    """Raised when publishing is not explicitly enabled."""


class PublishingError(RuntimeError):
    """Raised when the YouTube upload fails."""


@dataclass(frozen=True)
class PublishResult:
    video_id: str
    privacy_status: str
    uploaded_at: str


class YouTubePublisher:
    """Upload through the official YouTube Data API using pre-authorized OAuth credentials."""

    def __init__(self, settings: Settings, quota_database: Path | str = "data/jobs.sqlite3") -> None:
        self.settings = settings
        self.quota_database = str(quota_database)
        Path(self.quota_database).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.quota_database) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS upload_events (
                    video_id TEXT PRIMARY KEY, uploaded_at TEXT NOT NULL
                )
            """)

    def _service(self):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise PublishingError(
                "Install the optional YouTube dependencies: pip install -e '.[youtube]'."
            ) from exc
        if (
            not self.settings.youtube_credentials_json
            or not self.settings.youtube_credentials_json.get_secret_value().strip()
        ):
            raise PublishingError("YOUTUBE_CREDENTIALS_JSON is not configured.")
        try:
            credentials = Credentials.from_authorized_user_info(
                __import__("json").loads(self.settings.youtube_credentials_json.get_secret_value()),
                scopes=["https://www.googleapis.com/auth/youtube.upload"],
            )
            if not credentials.valid and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            if not credentials.valid:
                raise PublishingError("OAuth credentials are expired or require re-authorization.")
            return build("youtube", "v3", credentials=credentials, cache_discovery=False)
        except (ValueError, KeyError) as exc:
            raise PublishingError("YouTube OAuth credentials JSON is invalid.") from exc

    def publish(
        self, video_path: Path, *, title: str, description: str,
        approved: bool, privacy_status: str = "private",
    ) -> PublishResult:
        if not self.settings.uploads_enabled:
            raise PublishingDisabled("Uploads are disabled by configuration.")
        if self.settings.require_approval and not approved:
            raise PublishingDisabled("Explicit human approval is required before upload.")
        if privacy_status not in {"private", "unlisted", "public"}:
            raise ValueError("Invalid YouTube privacy status.")
        if privacy_status == "public" and self.settings.require_approval is False:
            raise PublishingDisabled("Public uploads require approval mode to remain enabled.")
        if not video_path.is_file() or video_path.stat().st_size == 0:
            raise PublishingError("Video file is missing or empty.")
        today = datetime.now(UTC).date().isoformat()
        with sqlite3.connect(self.quota_database) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM upload_events WHERE substr(uploaded_at,1,10)=?", (today,)
            ).fetchone()[0]
        if count >= self.settings.max_daily_uploads:
            raise PublishingDisabled("Daily upload quota reached; publishing is paused.")
        service = self._service()
        try:
            from googleapiclient.http import MediaFileUpload
            request = service.videos().insert(
                part="snippet,status",
                body={
                    "snippet": {"title": title[:100], "description": description[:5000],
                                "categoryId": "27"},
                    "status": {"privacyStatus": privacy_status},
                },
                media_body=MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True),
            )
            response = request.execute()
        except Exception as exc:
            raise PublishingError("YouTube upload failed; no automatic paid fallback is attempted.") from exc
        video_id = response.get("id")
        if not video_id:
            raise PublishingError("YouTube API did not return a video ID.")
        uploaded_at = datetime.now(UTC).isoformat()
        with sqlite3.connect(self.quota_database) as connection:
            connection.execute(
                "INSERT INTO upload_events(video_id, uploaded_at) VALUES (?, ?)",
                (video_id, uploaded_at),
            )
        return PublishResult(video_id, privacy_status, uploaded_at)
