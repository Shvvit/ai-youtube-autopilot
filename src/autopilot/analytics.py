"""Read-only YouTube Analytics adapter for channel feedback."""
from __future__ import annotations

import json
from datetime import date, timedelta

from autopilot.config import Settings
from autopilot.publishing import PublishingError


class YouTubeAnalyticsReader:
    """Fetch daily channel analytics using the official YouTube Analytics API."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def fetch_daily(self, *, days: int = 28) -> list[dict]:
        if not 1 <= days <= 90:
            raise ValueError("days must be between 1 and 90")
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise PublishingError("Install the optional YouTube dependencies.") from exc
        if (
            not self.settings.youtube_credentials_json
            or not self.settings.youtube_credentials_json.get_secret_value().strip()
        ):
            raise PublishingError("YOUTUBE_CREDENTIALS_JSON is not configured.")
        try:
            credentials_data = json.loads(
                self.settings.youtube_credentials_json.get_secret_value()
            )
            credentials = Credentials.from_authorized_user_info(
                credentials_data,
                scopes=[
                    "https://www.googleapis.com/auth/yt-analytics.readonly",
                    "https://www.googleapis.com/auth/youtube.readonly",
                ],
            )
            if not credentials.valid and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            if not credentials.valid:
                raise PublishingError("OAuth credentials are expired or require re-authorization.")
            service = build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)
            end_date = date.today() - timedelta(days=1)
            start_date = end_date - timedelta(days=days - 1)
            response = service.reports().query(
                ids="channel==MINE",
                startDate=start_date.isoformat(),
                endDate=end_date.isoformat(),
                metrics="views,estimatedMinutesWatched,averageViewDuration,likes,subscribersGained",
                dimensions="day",
                sort="day",
            ).execute()
        except PublishingError:
            raise
        except Exception as exc:
            raise PublishingError("YouTube Analytics request failed.") from exc
        headers = [item["name"] for item in response.get("columnHeaders", [])]
        return [dict(zip(headers, row, strict=False)) for row in response.get("rows", [])]
