# Roadmap

Status legend: [ ] planned, [x] implemented in the repository (tests/production deployment may still be pending).

## Phase 0 — repository foundation
- [x] Public repository scaffold and MIT license.
- [x] Safe environment-variable configuration.
- [x] Optional OpenRouter client with offline-friendly behavior.
- [x] Automated tests and CI workflow.

## Phase 1 — editorial pipeline
- [x] Topic candidate schema and deterministic scoring.
- [x] Google News RSS research adapter and evidence ranking.
- [x] Bounded public HTML fetcher with SSRF mitigations and response limits.
- [x] Claim extraction/assessment with source URL and exact-quote validation.
- [x] Conservative two-host evidence gate for supported/contradicted claims.
- [x] Script generation constrained to supported, cited claims.
- [ ] End-to-end CLI/job orchestration and production brief export.
- [ ] Human review queue and editorial approval UI.

## Phase 2 — remote media production
- [ ] Pluggable TTS providers.
- [ ] Asset sourcing with license/attribution metadata.
- [ ] Remote rendering worker and vertical-video template.
- [ ] Quality checks for duration, aspect ratio, audio, captions, and black frames.

## Phase 3 — dashboard and cloud state
- [ ] Dashboard for jobs, previews, approvals, and logs.
- [ ] Cloudflare D1 adapter.
- [ ] Cloudflare R2 asset adapter.
- [ ] Authentication and access controls.

## Phase 4 — YouTube integration
- [ ] OAuth flow and secure token storage.
- [ ] Private/unlisted test upload.
- [ ] Approval-gated publishing.
- [ ] Daily quotas, retry policy, and kill switch.
- [ ] Analytics ingestion.

## Phase 5 — supervised autonomy
- [ ] Scheduled topic discovery.
- [ ] Feedback loop based on channel analytics.
- [ ] Duplicate / low-value content detection.
- [ ] Operational monitoring and budget/quota guardrails.

## Non-goals
- No local GPU/CPU inference or rendering on the owner's PC.
- No bypassing platform limits, copyright, or YouTube policies.
- No promise of unlimited operation on free tiers.
