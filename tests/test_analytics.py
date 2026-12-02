import pytest

from autopilot.analytics import YouTubeAnalyticsReader
from autopilot.publishing import PublishingError
from autopilot.config import Settings


def test_analytics_reader_validates_date_window_before_network():
    reader = YouTubeAnalyticsReader(Settings())
    with pytest.raises(ValueError, match="between 1 and 90"):
        reader.fetch_daily(days=0)


def test_empty_youtube_credentials_are_reported_as_unconfigured():
    reader = YouTubeAnalyticsReader(
        Settings(_env_file=None, YOUTUBE_CREDENTIALS_JSON="")
    )
    with pytest.raises(PublishingError, match="not configured"):
        reader.fetch_daily(days=1)
