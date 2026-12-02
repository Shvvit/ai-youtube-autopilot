# Voice and video production

This stage connects the evidence-gated script agent to speech synthesis and a vertical MP4 render.

## Voice

`EdgeTTSProvider` is an optional adapter using the `edge-tts` Python package. It selects a voice to match the requested language:
- Polish: `pl-PL-ZofiaNeural` or `pl-PL-MarekNeural`
- English: `en-US-AriaNeural` or `en-US-GuyNeural`

The API accepts only `Polish` and `English`, keeping script language and narration voice aligned.

Install with `pip install -e ".[voice]"`. This adapter communicates with Microsoft's Edge online speech service through an unofficial client; it is not an SLA-backed API, and availability, quotas, and terms may change. It requires network access. The rest of the project and CI do not require this optional dependency.

Captions are split from narration into readable SRT chunks. Their timestamps are estimated proportionally from the script's estimated duration; they are not word-level forced alignment and may need adjustment against the final audio.

## Rendering

`FFmpegRenderer` creates a 1080×1920, 30 fps H.264/AAC MP4 with burned-in captions. It can use a single background image or a plain dark background. FFmpeg is invoked with an argument list (never through a shell) and a timeout. It is intended for a remote worker with FFmpeg installed, not for rendering on the user's PC.

A supplied background must:
- be a local raster image no larger than 20 MB,
- have an HTTPS source URL,
- include license and attribution metadata,
- have `rights_confirmed=True`.

This is a rights-metadata gate, not an automatic copyright determination. The manifest records asset provenance. Do not use scraped images without a license that permits the intended use.

## Orchestration

`ProductionPipeline.produce(report, output_dir)`:
1. generates a script from supported claims only,
2. creates and validates a 3–8 scene storyboard,
3. selects distinct CC0/public-domain-labelled visuals for every scene (otherwise the job stops),
4. synthesizes narration in the requested language and writes estimated-timing captions,
5. renders the multi-scene `short.mp4` with FFmpeg,
6. writes a production manifest and checks the MP4 with FFprobe.

The result is a draft artifact. There is no YouTube upload or autonomous publishing in this stage. FFmpeg, TTS service access, storage, and worker hosting must be provided by the deployment.
