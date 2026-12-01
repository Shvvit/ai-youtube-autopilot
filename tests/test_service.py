from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from autopilot.jobs import SQLiteJobStore
from autopilot.service import ServiceRuntime, create_app


class FakeOrchestrator:
    async def run(self, output_dir: Path, *, language: str):
        output_dir.mkdir(parents=True, exist_ok=True)
        return {"topic": "Test topic", "video_path": str(output_dir / "short.mp4"),
                "manifest_path": "", "quality_passed": True, "script_title": "Test"}


def test_control_api_auth_and_job_creation(tmp_path: Path):
    runtime = ServiceRuntime(SQLiteJobStore(tmp_path / "jobs.sqlite3"),
                              FakeOrchestrator(), tmp_path / "outputs", "x" * 32)
    client = TestClient(create_app(runtime))
    assert client.get("/api/jobs").status_code == 401
    response = client.post("/api/jobs", headers={"Authorization": "Bearer " + "x" * 32},
                           json={"language": "Polish"})
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert client.get("/health").json()["status"] == "ok"
