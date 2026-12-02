from pathlib import Path

import pytest

from autopilot.jobs import JobTransitionError, SQLiteJobStore


def test_job_lifecycle_requires_approval(tmp_path: Path):
    store = SQLiteJobStore(tmp_path / "jobs.sqlite3")
    job = store.create(str(tmp_path / "output"))
    assert job.status == "queued"
    running = store.transition(job.id, "running")
    assert running.status == "running"
    review = store.transition(job.id, "awaiting_approval", topic="Test", video_path="/tmp/short.mp4")
    assert review.status == "awaiting_approval"
    with pytest.raises(JobTransitionError):
        store.transition(job.id, "published")
    approved = store.transition(job.id, "approved")
    assert approved.approved_at
    published = store.transition(job.id, "published", metadata={"youtube_video_id": "abc"})
    assert published.metadata["youtube_video_id"] == "abc"


def test_job_store_persists_and_rejects_invalid_limit(tmp_path: Path):
    path = tmp_path / "jobs.sqlite3"
    store = SQLiteJobStore(path)
    job = store.create("/output")
    assert SQLiteJobStore(path).get(job.id).id == job.id
    with pytest.raises(ValueError):
        store.list(0)


def test_failed_job_can_be_retried_but_published_job_is_terminal(tmp_path: Path):
    store = SQLiteJobStore(tmp_path / "jobs.sqlite3")
    job = store.create("/output")
    store.transition(job.id, "running")
    store.transition(job.id, "failed", error="Temporary provider outage")
    assert store.transition(job.id, "queued").status == "queued"
    store.transition(job.id, "running")
    store.transition(job.id, "awaiting_approval")
    store.transition(job.id, "approved")
    store.transition(job.id, "published")
    with pytest.raises(JobTransitionError):
        store.transition(job.id, "queued")


def test_approved_job_can_be_rejected_before_publication(tmp_path: Path):
    store = SQLiteJobStore(tmp_path / "jobs.sqlite3")
    job = store.create("/output")
    store.transition(job.id, "running")
    store.transition(job.id, "awaiting_approval")
    store.transition(job.id, "approved")
    rejected = store.transition(job.id, "rejected")
    assert rejected.status == "rejected"
