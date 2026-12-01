"""Authenticated FastAPI control panel and job API."""
from __future__ import annotations

import asyncio
import hmac
from pathlib import Path
from typing import Any

from autopilot.jobs import JobTransitionError, SQLiteJobStore
from autopilot.orchestrator import AutopilotOrchestrator

try:
    from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
    from fastapi.responses import HTMLResponse
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - optional service extra
    raise RuntimeError("Install the service extra: pip install -e '.[service]'.") from exc


class CreateJobRequest(BaseModel):
    language: str = Field(default="Polish", min_length=2, max_length=30)


class ServiceRuntime:
    def __init__(
        self, store: SQLiteJobStore, orchestrator: AutopilotOrchestrator,
        output_root: Path, api_token: str,
    ) -> None:
        if len(api_token) < 24:
            raise ValueError("AUTOPILOT_API_TOKEN must contain at least 24 characters.")
        self.store = store
        self.orchestrator = orchestrator
        self.output_root = output_root
        self.api_token = api_token
        self.tasks: dict[str, asyncio.Task] = {}

    def authenticate(self, authorization: str | None) -> None:
        expected = f"Bearer {self.api_token}"
        if authorization is None or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")


def create_app(
    runtime: ServiceRuntime, publisher: Any | None = None,
    analytics_reader: Any | None = None,
) -> FastAPI:
    app = FastAPI(title="AI YouTube Autopilot", version="0.2.0")

    async def execute_job(job_id: str, language: str) -> None:
        job = runtime.store.get(job_id)
        if job is None:
            return
        runtime.store.transition(job_id, "running")
        output_dir = runtime.output_root / job_id
        try:
            result = await runtime.orchestrator.run(output_dir, language=language)
            runtime.store.transition(
                job_id, "awaiting_approval", topic=result["topic"],
                video_path=result["video_path"], metadata=result,
            )
        except Exception as exc:  # noqa: BLE001
            runtime.store.transition(job_id, "failed", error=f"{type(exc).__name__}: {exc}")

    @app.get("/", response_class=HTMLResponse)
    async def dashboard() -> str:
        return _DASHBOARD

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/jobs")
    async def list_jobs(authorization: str | None = Header(default=None), limit: int = 50):
        runtime.authenticate(authorization)
        return [job.__dict__ for job in runtime.store.list(limit)]

    @app.post("/api/jobs", status_code=202)
    async def create_job(
        request: CreateJobRequest, background: BackgroundTasks,
        authorization: str | None = Header(default=None),
    ):
        runtime.authenticate(authorization)
        job = runtime.store.create(str(runtime.output_root), metadata={"language": request.language})
        background.add_task(execute_job, job.id, request.language)
        return job.__dict__

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str, authorization: str | None = Header(default=None)):
        runtime.authenticate(authorization)
        job = runtime.store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job.__dict__

    @app.post("/api/jobs/{job_id}/retry", status_code=202)
    async def retry_job(
        job_id: str, background: BackgroundTasks,
        authorization: str | None = Header(default=None),
    ):
        runtime.authenticate(authorization)
        try:
            job = runtime.store.transition(job_id, "queued", error=None)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found.") from exc
        except JobTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        background.add_task(execute_job, job.id, (job.metadata or {}).get("language", "Polish"))
        return job.__dict__

    @app.post("/api/jobs/{job_id}/approve")
    async def approve_job(job_id: str, authorization: str | None = Header(default=None)):
        runtime.authenticate(authorization)
        try:
            job = runtime.store.transition(job_id, "approved")
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found.") from exc
        except JobTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return job.__dict__

    @app.post("/api/jobs/{job_id}/reject")
    async def reject_job(job_id: str, authorization: str | None = Header(default=None)):
        runtime.authenticate(authorization)
        try:
            job = runtime.store.transition(job_id, "rejected")
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found.") from exc
        except JobTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return job.__dict__

    @app.get("/api/analytics")
    async def analytics(authorization: str | None = Header(default=None), days: int = 28):
        runtime.authenticate(authorization)
        if analytics_reader is None:
            raise HTTPException(status_code=503, detail="YouTube Analytics is not configured.")
        try:
            return await asyncio.to_thread(analytics_reader.fetch_daily, days=days)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Analytics request failed.") from exc

    @app.post("/api/jobs/{job_id}/publish")
    async def publish_job(job_id: str, authorization: str | None = Header(default=None)):
        runtime.authenticate(authorization)
        if publisher is None:
            raise HTTPException(status_code=503, detail="YouTube publisher is not configured.")
        try:
            job = runtime.store.get(job_id)
            if job is None:
                raise HTTPException(status_code=404, detail="Job not found.")
            if job.status != "approved":
                raise HTTPException(status_code=409, detail="Approve this job before publishing.")
            result = publisher.publish(
                Path(job.video_path or ""), title=job.topic or "YouTube Short",
                description=f"Sources and production manifest are stored with job {job.id}.",
                approved=bool(job.approved_at), privacy_status="private",
            )
            updated = runtime.store.transition(
                job_id, "published", metadata={"youtube_video_id": result.video_id},
            )
            return updated.__dict__
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


_DASHBOARD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI YouTube Autopilot</title><style>
:root{color-scheme:dark;font:16px system-ui;background:#0b0e13;color:#e8edf5}
body{max-width:980px;margin:40px auto;padding:0 20px}h1{font-size:28px}
p{color:#aab5c5}.panel{background:#151b25;border:1px solid #293345;border-radius:14px;padding:20px;margin:18px 0}
input,button{background:#0d131d;color:#eef;border:1px solid #39465b;border-radius:8px;padding:11px}
button{cursor:pointer;background:#2459a6;border:0}button:hover{background:#3475ce}
.row{display:flex;gap:10px;flex-wrap:wrap}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#b8c8dd}
small{color:#92a0b3}.warning{color:#f3c779}
</style></head><body><h1>AI YouTube Autopilot</h1>
<p>Cloud control panel · drafts require explicit approval · uploads are private by default</p>
<div class="panel"><h3>Connect to your control API</h3><div class="row">
<input id="token" type="password" placeholder="API token" autocomplete="off">
<button onclick="loadJobs()">Load jobs</button><button onclick="createJob()">Create Short</button></div>
<p class="warning">Keep this token private. This browser page does not store it after reload.</p></div>
<div class="panel"><h3>Jobs</h3><pre id="jobs">Enter your API token and load jobs.</pre></div>
<script>
async function api(path,method="GET",body){const token=document.getElementById("token").value;
const response=await fetch(path,{method,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},
body:body?JSON.stringify(body):undefined});const data=await response.json();
if(!response.ok)throw new Error(data.detail||response.statusText);return data}
async function loadJobs(){try{document.getElementById("jobs").textContent=JSON.stringify(await api("/api/jobs"),null,2)}
catch(e){document.getElementById("jobs").textContent=e.message}}
async function createJob(){try{await api("/api/jobs","POST",{language:"Polish"});await loadJobs()}
catch(e){document.getElementById("jobs").textContent=e.message}}
</script></body></html>"""
