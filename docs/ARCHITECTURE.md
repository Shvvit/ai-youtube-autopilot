# Architecture

## Principles

1. **Cloud-first:** the owner's PC is only a browser/control client. Inference, TTS, downloads,
   orchestration, FFmpeg and FFprobe run on the configured remote worker.
2. **Provider-aware:** model, research, visual, voice, render and publishing adapters are isolated.
3. **Free-tier aware:** provider errors are visible; there is no silent paid fallback.
4. **Approval-gated:** generated drafts enter an approval queue only after the technical quality
   gate passes. YouTube upload requires a separate explicit approval.
5. **Traceability:** topics, research, fact-check assessments, scripts, storyboards, source URLs,
   asset license metadata, manifests and job states are persisted with each job.

## Implemented components

- **Dashboard/API:** FastAPI dashboard, bearer-token authentication, job creation/status/detail,
  retry, approval/rejection, publishing and analytics endpoints.
- **Orchestrator:** topic ideation → research → fact-check → script → storyboard → visual selection
  → TTS/captions → multi-scene rendering → FFprobe quality gate.
- **Model gateway:** OpenRouter-compatible chat client. Model/provider errors stop the job.
- **Research:** Google News RSS with Bing News fallback, plus bounded public HTML fetcher with public-IP and redirect checks.
- **Visual assets:** Wikimedia Commons search; only CC0/public-domain-labelled files are auto-selected.
  Other licenses are not downloaded by the automatic visual agent.
- **Media:** optional Edge TTS, estimated SRT, FFmpeg 1080×1920 output, FFprobe validation.
- **State:** SQLite job store and upload quota ledger on a persistent worker volume.
- **Publisher/analytics:** optional official YouTube Data API upload and read-only YouTube Analytics API.

## Job state machine

`queued → running → awaiting_approval → approved → published`

A draft may be rejected while awaiting approval or have its approval revoked before upload.
A job may fail or pause; failed/paused jobs can be retried. Drafts that fail quality checks
are not placed in the approval queue. Rejected and published jobs are terminal in this MVP.

## Deployment model

A single cloud VM/container runs the Python API and worker. SQLite and rendered artifacts
live on durable mounted storage. FFmpeg and FFprobe are installed in the remote worker image.
A hosting-platform cron can trigger the authenticated job API. HTTPS/reverse proxy, secrets,
backups and monitoring are deployment responsibilities.

Cloudflare D1/R2 adapters, distributed queues, multi-instance coordination and a fully managed
control plane are not included in this MVP. Free-tier limits are provider-dependent.

## Security boundaries

- Never put API keys, OAuth JSON, refresh tokens or service credentials in source control,
  prompts, logs or generated artifacts.
- Treat web pages, RSS text and model output as untrusted input.
- The HTML fetcher uses URL, redirect, timeout, response-size and public-IP checks; production
  still needs network-level egress restrictions against metadata/private services.
- No arbitrary model-generated shell execution.
- Uploads are disabled by default, require human approval, and are daily-quota limited.
