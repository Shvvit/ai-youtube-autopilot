from pathlib import Path

import pytest

from autopilot.config import Settings
from autopilot.publishing import PublishingDisabled, PublishingError, YouTubePublisher


def test_youtube_upload_is_disabled_by_default(tmp_path: Path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"mp4")
    publisher = YouTubePublisher(Settings(), tmp_path / "quota.sqlite3")
    with pytest.raises(PublishingDisabled, match="disabled"):
        publisher.publish(video, title="Test Short", description="", approved=True)


def test_youtube_upload_requires_approval(tmp_path: Path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"mp4")
    settings = Settings(_env_file=None, AUTOPILOT_UPLOADS_ENABLED=True)
    publisher = YouTubePublisher(settings, tmp_path / "quota.sqlite3")
    with pytest.raises(PublishingDisabled, match="approval"):
        publisher.publish(video, title="Test Short", description="", approved=False)


def test_empty_youtube_credentials_are_reported_as_unconfigured(tmp_path: Path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"mp4")
    settings = Settings(
        _env_file=None,
        AUTOPILOT_UPLOADS_ENABLED=True,
        YOUTUBE_CREDENTIALS_JSON="",
    )
    publisher = YouTubePublisher(settings, tmp_path / "quota.sqlite3")
    with pytest.raises(PublishingError, match="not configured"):
        publisher.publish(video, title="Test Short", description="", approved=True)
