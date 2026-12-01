# Architecture

## Principles

1. **Cloud-first, not PC-hosted.** The owner's computer is only a browser/control client. Background jobs run on configured remote services.
2. **Provider-neutral.** Business logic depends on interfaces, not on one model, TTS vendor, renderer, or storage vendor.
3. **Free-tier aware.** Providers expose availability, errors, and quotas. The scheduler pauses safely when capacity is unavailable.
4. **Approval-gated publishing.** A generated asset is a draft until a human approves it. Uploading is disabled by default.
5. **Traceability.** Store prompt/model metadata, source URLs, asset licenses, decisions, and job status.

## Logical components

- **Dashboard:** browser UI for configuration, job status, preview, approval, and emergency stop.
- **API/control plane:** authenticated endpoints to create jobs and read state.
- **Orchestrator:** advances jobs through explicit states; never executes untrusted model output as code.
- **Agents:** narrow tasks such as topic discovery, scripting, fact review, and quality review.
- **Model gateway:** OpenRouter-compatible adapter with timeout, retry, and fallback handling.
- **Media providers:** TTS, image/asset acquisition, and rendering adapters.
- **Storage:** database for structured state; object storage for media.
- **Publisher:** YouTube API integration, disabled until OAuth and explicit enablement.

## Initial job state machine

`queued -> researching -> scripted -> awaiting_approval -> producing -> quality_check -> ready_to_publish -> published`

Any state can transition to `failed` or `paused` with a recorded reason. Rejected drafts return to `scripted` or `queued`, never directly to publishing.

## Deployment target (planned)

- Cloudflare Workers: lightweight API and scheduling/control endpoints.
- Cloudflare D1: job metadata and configuration.
- Cloudflare R2: scripts, audio, images, rendered video.
- Remote render worker: disposable/replaceable compute; GitHub Actions is suitable for CI and occasional small tasks, not assumed to provide unlimited rendering.
- GitHub Pages or Cloudflare Pages: dashboard hosting.

These are target integrations, not claims that deployment already exists. Confirm current free-tier quotas before deployment.

## Security boundaries

- Never put secrets in source control, prompts, logs, or generated artifacts.
- Treat web pages, transcripts, comments, and model output as untrusted input.
- Do not let agents execute arbitrary shell commands or upload without policy checks.
- Use least-privilege tokens and separate development from production credentials.
