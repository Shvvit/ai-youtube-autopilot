# Post-MVP hardening and validation

The defined MVP application code is complete. These tasks are the next verification and
improvement cycle; checking them requires a real worker environment, provider access, or
the channel owner's credentials.

## Reproducible integration tests
- [ ] Build and run the Docker image on a clean machine.
- [ ] Run one real end-to-end job with an available OpenRouter model.
- [ ] Verify a real Edge TTS audio file and inspect the generated SRT timing.
- [ ] Render a real multi-scene MP4 with FFmpeg and inspect it visually and acoustically.
- [ ] Run FFprobe on the real output and verify the full narration is not truncated.
- [ ] Verify Commons source pages, attribution and license metadata for every selected asset.
- [ ] Test provider timeouts, rate limits, invalid model JSON and exhausted free quotas.

## YouTube and operations
- [ ] Complete OAuth with upload and Analytics read scopes on the intended channel.
- [ ] Make one private test upload and verify description/source links, audio, captions and privacy.
- [ ] Verify the daily quota ledger against the channel's actual API quota.
- [ ] Configure HTTPS, access restrictions, persistent volume, backups and a restore test.
- [ ] Configure an external scheduler, logs, alerts and a kill switch.
- [ ] Test worker restart/recovery and disk-full behavior.
- [ ] Review the current Google, OpenRouter, Edge TTS and Wikimedia terms/quotas before launch.

## Product improvements
- [ ] Word-level caption alignment.
- [ ] Better motion graphics, scene transitions and source-image quality scoring.
- [ ] Duplicate-content and script similarity checks.
- [ ] Feed channel analytics into topic selection.
- [ ] Multi-worker queue and object storage if the service grows beyond one worker.

Do not enable unattended public publishing until the private-upload test and operational
recovery checks pass. No provider is assumed to offer unlimited free usage.
