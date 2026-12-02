# Roadmap

**MVP implementation: 100% of the defined single-worker, supervised MVP code path is implemented.** This is code completeness, not a claim that the service is deployed, production-hardened, or available on unlimited free hosting.

Status legend: [x] implemented in the repository; [ ] advanced improvements or deployment validation remain.

## Phase 0 — foundation
- [x] Public repository scaffold, MIT license, configuration and CI.
- [x] OpenRouter client with explicit error handling and no silent paid fallback.
- [x] Automated tests and Ruff lint.

## Phase 1 — editorial pipeline
- [x] Topic ideation and deterministic scoring.
- [x] Google News/Bing News RSS research and bounded public HTML retrieval.
- [x] Claim extraction/assessment with fetched-source URLs and exact-quote validation.
- [x] Conservative two-host corroboration gate.
- [x] Evidence-constrained Shorts script generation.
- [x] 3–8-scene storyboard constrained to verified claims and exact script excerpts.
- [x] End-to-end topic → research → fact-check → script job orchestration.
- [x] JSON production artifacts for topics, research, fact-check, script and storyboard.

## Phase 2 — media production
- [x] Optional Polish/English TTS and estimated SRT captions.
- [x] Wikimedia Commons discovery with CC0/public-domain-only automatic selection.
- [x] Rights metadata and attribution in the production manifest; other licenses are not auto-selected.
- [x] Multi-scene 1080×1920 / 30 fps FFmpeg rendering.
- [x] FFprobe checks for video/audio streams, resolution, frame rate, duration and rights metadata.
- [x] Quality-gate failure prevents a draft from entering the approval queue.
- [ ] Word-level caption alignment and perceptual audio/video quality analysis.

## Phase 3 — control plane and worker
- [x] FastAPI dashboard and authenticated job API.
- [x] SQLite persistent job state, status transitions, approval/rejection and retry.
- [x] Environment-driven remote worker assembly and command-line entrypoint.
- [x] Docker image and Compose deployment template.
- [x] Authenticated in-browser draft video preview.
- [x] Deployment guide for HTTPS, persistent disk, secrets and remote FFmpeg.
- [ ] Actual cloud deployment, TLS/domain setup, backups, monitoring and restore test.
- [ ] Multi-worker queue/locking and external object storage (SQLite currently assumes one worker volume).

## Phase 4 — YouTube
- [x] Optional official YouTube Data API upload adapter.
- [x] Explicit approval gate, private-by-default upload, daily quota ledger and uploads disabled by default.
- [x] Read-only YouTube Analytics adapter and authenticated endpoint.
- [ ] Complete OAuth consent/refresh lifecycle validation on the target channel.
- [ ] Real private/unlisted test upload and end-to-end verification.
- [ ] Automated analytics feedback into topic selection.

## Phase 5 — supervised operation
- [x] External scheduler can trigger authenticated job creation through the API.
- [x] Failed jobs can be retried explicitly; provider errors are visible.
- [ ] Configure and verify a real external schedule and alerting.
- [ ] Duplicate-content/originality scoring and channel-specific editorial feedback.
- [ ] Long-running soak tests, quota simulations and recovery tests.

## MVP completion criteria

The repository includes the complete application path from topic discovery through a quality-checked draft, a dashboard/API, an approval gate, optional YouTube publishing, and analytics access. The remaining unchecked items are deployment/operations and advanced quality improvements. Do not claim production readiness until those items are validated on the actual cloud account and YouTube channel.

## Non-goals
- No local GPU/CPU inference or video rendering on the owner's PC.
- No copyright bypass, platform-limit bypass, or silent switch to paid providers.
- No promise of unlimited operation on free tiers.
