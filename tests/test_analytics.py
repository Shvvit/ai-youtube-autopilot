import pytest

from autopilot.analytics import YouTubeAnalyticsReader
from autopilot.config import Settings


def test_analytics_reader_validates_date_window_before_network():
    reader = YouTubeAnalyticsReader(Settings())
    with pytest.raises(ValueError, match="between 1 and 90"):
        reader.fetch_daily(days=0)
