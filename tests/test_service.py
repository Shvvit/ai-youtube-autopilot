from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from autopilot.jobs import SQLiteJobStore
from autopilot.service import ServiceRuntime, create_app


class FakeOrchestrator:
    async def run(self, output_dir: Path, *, language: str):
        output_dir.mkdir(parents=True, exist_ok=True)
        video = output_dir / "short.mp4"
        video.write_bytes(b"test mp4 bytes")
        return {"topic": "Test topic", "video_path": str(video),
                "manifest_path": "", "quality_passed": True, "script_title": "Test"}


class FakeAnalytics:
    def fetch_daily(self, *, days: int):
        return [{"day": "2026-01-01", "views": 10}]


def test_control_api_auth_and_job_creation(tmp_path: Path):
    token = "x" * 32
    runtime = ServiceRuntime(SQLiteJobStore(tmp_path / "jobs.sqlite3"),
                              FakeOrchestrator(), tmp_path / "outputs", token)
    client = TestClient(create_app(runtime, analytics_reader=FakeAnalytics()))
    assert client.get("/api/jobs").status_code == 401
    response = client.post("/api/jobs", headers={"Authorization": "Bearer " + token},
                           json={"language": "Polish"})
    assert response.status_code == 202
    job_id = response.json()["id"]
    job = client.get("/api/jobs/" + job_id, headers={"Authorization": "Bearer " + token})
    assert job.status_code == 200
    assert job.json()["status"] == "awaiting_approval"
    duplicate = client.post(
        "/api/jobs",
        headers={"Authorization": "Bearer " + token},
        json={"language": "Polish"},
    )
    assert duplicate.status_code == 409
    preview = client.get("/api/jobs/" + job_id + "/video", headers={"Authorization": "Bearer " + token})
    assert preview.status_code == 200 and preview.content == b"test mp4 bytes"
    assert client.post("/api/jobs/" + job_id + "/approve",
                       headers={"Authorization": "Bearer " + token}).json()["status"] == "approved"
    assert client.get("/api/analytics", headers={"Authorization": "Bearer " + token}).json()
    assert client.get("/health").json()["status"] == "ok"
    invalid_language = client.post(
        "/api/jobs",
        headers={"Authorization": "Bearer " + token},
        json={"language": "Klingon"},
    )
    assert invalid_language.status_code == 422
    assert client.get(
        "/api/jobs?limit=201",
        headers={"Authorization": "Bearer " + token},
    ).status_code == 422


def test_api_rejects_approval_before_job_is_ready(tmp_path: Path):
    token = "y" * 32
    store = SQLiteJobStore(tmp_path / "jobs.sqlite3")
    runtime = ServiceRuntime(store, FakeOrchestrator(), tmp_path / "outputs", token)
    client = TestClient(create_app(runtime))
    job = store.create(str(tmp_path / "output"))
    response = client.post(
        "/api/jobs/" + job.id + "/approve",
        headers={"Authorization": "Bearer " + token},
    )
    assert response.status_code == 409
