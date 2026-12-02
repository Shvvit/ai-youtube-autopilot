"""Authenticated FastAPI control panel and job API."""
from __future__ import annotations

import asyncio
import hmac
import json
from pathlib import Path
from typing import Any, Literal

from autopilot.jobs import JobTransitionError, SQLiteJobStore
from autopilot.orchestrator import AutopilotOrchestrator
from autopilot.publishing import PublishingDisabled

try:
    from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query
    from fastapi.responses import FileResponse, HTMLResponse
    from pydantic import BaseModel
except ImportError as exc:  # pragma: no cover - optional service extra
    raise RuntimeError("Install the service extra: pip install -e '.[service]'.") from exc


class CreateJobRequest(BaseModel):
    language: Literal["Polish", "English"] = "Polish"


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
        self.publish_lock = asyncio.Lock()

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
    async def list_jobs(
        authorization: str | None = Header(default=None),
        limit: int = Query(default=50, ge=1, le=200),
    ):
        runtime.authenticate(authorization)
        return [job.__dict__ for job in runtime.store.list(limit)]

    @app.post("/api/jobs", status_code=202)
    async def create_job(
        request: CreateJobRequest, background: BackgroundTasks,
        authorization: str | None = Header(default=None),
    ):
        runtime.authenticate(authorization)
        active_statuses = {"queued", "running", "awaiting_approval", "approved"}
        if any(job.status in active_statuses for job in runtime.store.list(200)):
            raise HTTPException(
                status_code=409,
                detail="A previous Short is still active or awaiting review. Finish or reject it before creating another.",
            )
        job = runtime.store.create(str(runtime.output_root), metadata={"language": request.language})
        background.add_task(execute_job, job.id, request.language)
        return job.__dict__

    @app.get("/api/jobs/{job_id}/video")
    async def preview_video(job_id: str, authorization: str | None = Header(default=None)):
        runtime.authenticate(authorization)
        job = runtime.store.get(job_id)
        if job is None or not job.video_path:
            raise HTTPException(status_code=404, detail="Video not found.")
        root = runtime.output_root.resolve()
        video = Path(job.video_path).resolve()
        if not video.is_relative_to(root) or not video.is_file():
            raise HTTPException(status_code=404, detail="Video not found.")
        return FileResponse(video, media_type="video/mp4", filename="short.mp4")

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
        current = runtime.store.get(job_id)
        if current is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        active_statuses = {"queued", "running", "awaiting_approval", "approved"}
        if any(
            item.id != job_id and item.status in active_statuses
            for item in runtime.store.list(200)
        ):
            raise HTTPException(
                status_code=409,
                detail="Another Short is still active or awaiting review. Finish or reject it before retrying.",
            )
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
        async with runtime.publish_lock:
            try:
                job = runtime.store.get(job_id)
                if job is None:
                    raise HTTPException(status_code=404, detail="Job not found.")
                if job.status != "approved":
                    raise HTTPException(status_code=409, detail="Approve this job before publishing.")
                metadata = job.metadata or {}
                manifest_value = metadata.get("manifest_path")
                if not isinstance(manifest_value, str) or not manifest_value:
                    raise HTTPException(status_code=409, detail="A production manifest is required before publishing.")
                manifest_path = Path(manifest_value).resolve()
                if (
                    not manifest_path.is_relative_to(runtime.output_root.resolve())
                    or not manifest_path.is_file()
                ):
                    raise HTTPException(status_code=409, detail="The production manifest is unavailable.")
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise HTTPException(status_code=409, detail="The production manifest is invalid.") from exc
                visual_assets = manifest.get("visual_assets", []) if isinstance(manifest, dict) else []
                if not isinstance(visual_assets, list) or not visual_assets:
                    raise HTTPException(status_code=409, detail="Visual asset credits are required before publishing.")
                credit_lines = []
                for asset in visual_assets:
                    if not isinstance(asset, dict):
                        raise HTTPException(status_code=409, detail="A visual asset credit is invalid.")
                    attribution = asset.get("attribution")
                    license_name = asset.get("license")
                    source_url = asset.get("source_url")
                    if (
                        not all(isinstance(value, str) and value.strip() for value in (attribution, license_name, source_url))
                        or asset.get("rights_confirmed") is not True
                        or not source_url.startswith("https://")
                    ):
                        raise HTTPException(status_code=409, detail="A visual asset is missing confirmed rights, attribution, or license metadata.")
                    attribution = " ".join(attribution.split())
                    license_name = " ".join(license_name.split())
                    credit_lines.append(f"{attribution} — {license_name} — {source_url}")
                source_urls = metadata.get("source_urls", [])
                if not isinstance(source_urls, list):
                    source_urls = []
                description_lines = ["Sources:", *[
                    url for url in source_urls if isinstance(url, str) and url.startswith(("https://", "http://"))
                ], "", "Visual credits:", *credit_lines]
                description = "\n".join(description_lines)
                if len(description) > 5000:
                    raise HTTPException(
                        status_code=409,
                        detail="Source and visual credits exceed YouTube's description limit; review the credits before publishing.",
                    )
                result = await asyncio.to_thread(
                    publisher.publish, Path(job.video_path or ""),
                    title=metadata.get("script_title") or job.topic or "YouTube Short",
                    description=description,
                    approved=bool(job.approved_at), privacy_status="private",
                )
                updated = runtime.store.transition(
                    job_id, "published", metadata={"youtube_video_id": result.video_id},
                )
                return updated.__dict__
            except HTTPException:
                raise
            except PublishingDisabled as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except Exception as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


_DASHBOARD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI YouTube Autopilot</title><style>
:root{color-scheme:dark;font:16px system-ui;background:#0b0e13;color:#e8edf5}
body{max-width:980px;margin:40px auto;padding:0 20px}h1{font-size:28px}
p{color:#aab5c5}.panel,.job{background:#151b25;border:1px solid #293345;border-radius:14px;padding:20px;margin:18px 0}
input,button{background:#0d131d;color:#eef;border:1px solid #39465b;border-radius:8px;padding:11px}
button{cursor:pointer;background:#2459a6;border:0}button:hover{background:#3475ce}
button.secondary{background:#354154}.row{display:flex;gap:10px;flex-wrap:wrap}
small,.muted{color:#92a0b3}.warning{color:#f3c779}.job h3{margin:0 0 8px}
.status{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#9fc5ff}
pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#b8c8dd}
</style></head><body><h1>AI YouTube Autopilot</h1>
<p>Cloud control panel · drafts require explicit approval · uploads are private by default</p>
<div class="panel"><h3>Control API</h3><div class="row">
<input id="token" type="password" placeholder="API token" autocomplete="off">
<button onclick="loadJobs()">Refresh jobs</button><button onclick="createJob()">Create Short</button>
<button class="secondary" onclick="loadAnalytics()">Analytics</button></div>
<p class="warning">Keep this token private. It is held only in this page until you close or reload it.</p>
<pre id="analytics" class="muted"></pre></div>
<div id="jobs"><p class="muted">Enter your API token and load jobs.</p></div>
<script>
async function api(path,method="GET",body){const token=document.getElementById("token").value;
const response=await fetch(path,{method,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},
body:body?JSON.stringify(body):undefined});const data=await response.json();
if(!response.ok)throw new Error(data.detail||response.statusText);return data}
async function loadJobs(){const root=document.getElementById("jobs");try{const jobs=await api("/api/jobs");
root.replaceChildren();if(!jobs.length){root.textContent="No jobs yet.";return}
for(const job of jobs){const card=document.createElement("section");card.className="job";
const title=document.createElement("h3");title.textContent=job.topic||"New Short";
const status=document.createElement("div");status.className="status";status.textContent=job.status;
const id=document.createElement("small");id.textContent=job.id;
const error=document.createElement("p");error.textContent=job.error||"";
card.append(title,status,id,error);\nif(job.video_path){const preview=document.createElement("button");preview.className="secondary";preview.textContent="Preview video";\npreview.onclick=async()=>{try{const response=await fetch("/api/jobs/"+encodeURIComponent(job.id)+"/video",{headers:{"Authorization":"Bearer "+document.getElementById("token").value}});if(!response.ok)throw new Error("Preview unavailable");const video=document.createElement("video");video.controls=true;video.playsInline=true;video.style.width="100%";video.style.maxWidth="360px";video.src=URL.createObjectURL(await response.blob());card.append(video)}catch(e){error.textContent=e.message}};card.append(preview)}
const actions=document.createElement("div");actions.className="row";
function add(label,action){const button=document.createElement("button");button.textContent=label;
button.onclick=async()=>{try{await api("/api/jobs/"+encodeURIComponent(job.id)+"/"+action,"POST");await loadJobs()}
catch(e){error.textContent=e.message}};actions.append(button)}
if(job.status==="awaiting_approval"){add("Approve","approve");add("Reject","reject")}
if(job.status==="approved"){add("Publish private","publish");add("Revoke approval","reject")}
if(job.status==="failed"||job.status==="paused")add("Retry","retry");
card.append(actions);root.append(card)}}
catch(e){root.textContent=e.message}}
async function createJob(){try{await api("/api/jobs","POST",{language:"Polish"});await loadJobs()}
catch(e){document.getElementById("jobs").textContent=e.message}}
async function loadAnalytics(){try{document.getElementById("analytics").textContent=
JSON.stringify(await api("/api/analytics?days=28"),null,2)}
catch(e){document.getElementById("analytics").textContent=e.message}}
</script></body></html>"""
