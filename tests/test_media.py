import asyncio
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot.media.captions import build_captions, write_srt
from autopilot.media.render import FFmpegRenderer, RenderError, VisualAsset
from autopilot.media.voice import EdgeTTSProvider, VoiceGenerationError


def test_caption_chunks_are_bounded_and_cover_duration(tmp_path: Path) -> None:
    captions = build_captions(
        "To jest pierwsze zdanie. " + "Bardzo ważna informacja dla widzów. " * 8,
        40,
        max_chars=48,
    )
    assert len(captions) > 1
    assert captions[0].start_seconds == 0
    assert captions[-1].end_seconds == 40
    assert all(len(item.text) <= 48 for item in captions)
    path = write_srt(captions, tmp_path / "captions.srt")
    assert "-->" in path.read_text(encoding="utf-8")


def test_edge_tts_provider_uses_optional_client_and_creates_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            assert text and voice == "pl-PL-ZofiaNeural"

        async def save(self, path: str) -> None:
            Path(path).write_bytes(b"x" * 2048)

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    monkeypatch.setattr("autopilot.media.voice.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.voice.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout='{"format":{"duration":"24.984"}}'
    ))
    script = SimpleNamespace(
        hook="Zobacz, co się stało.",
        narration="To jest przykładowa narracja do testu. " * 8,
        closing="Zostaw swoją opinię.",
        estimated_seconds=35,
    )
    artifact = asyncio.run(EdgeTTSProvider().synthesize(script, tmp_path))
    assert artifact.audio_path.is_file()
    assert artifact.captions_path.is_file()
    assert artifact.duration_seconds == 24.984
    assert artifact.timing_is_estimated
    assert "00:00:24,984" in artifact.captions_path.read_text(encoding="utf-8")


def test_edge_tts_selects_english_voice_when_requested(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            captured["voice"] = voice

        async def save(self, path: str) -> None:
            Path(path).write_bytes(b"x" * 2048)

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    monkeypatch.setattr("autopilot.media.voice.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.voice.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout='{"format":{"duration":"35.0"}}'
    ))
    script = SimpleNamespace(
        hook="Look at this.", narration="This is a sufficiently long English narration. " * 8,
        closing="Tell us what you think.", estimated_seconds=35,
    )
    artifact = asyncio.run(EdgeTTSProvider().synthesize(script, tmp_path, language="English"))
    assert captured["voice"] == "en-US-AriaNeural"
    assert artifact.voice == "en-US-AriaNeural"


def test_edge_tts_reports_missing_optional_dependency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(sys.modules, "edge_tts", raising=False)
    # Force import failure without relying on the test environment's installed packages.
    import builtins

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "edge_tts":
            raise ImportError("not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    script = SimpleNamespace(hook="Hook", narration="Narracja", closing="Koniec", estimated_seconds=30)
    with pytest.raises(VoiceGenerationError, match="optional voice dependency"):
        asyncio.run(EdgeTTSProvider().synthesize(script, tmp_path))


def test_renderer_requires_confirmed_asset_rights(tmp_path: Path) -> None:
    image = tmp_path / "background.png"
    image.write_bytes(b"fake image")
    asset = VisualAsset(
        path=image,
        source_url="https://images.example/background.png",
        license_name="CC0",
        attribution="Creator",
        rights_confirmed=False,
    )
    with pytest.raises(RenderError, match="rights"):
        FFmpegRenderer()._validate_asset(asset)


def test_renderer_uses_argument_list_and_writes_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    audio = tmp_path / "voice.mp3"
    captions = tmp_path / "captions.srt"
    audio.write_bytes(b"a" * 2048)
    captions.write_text("1\n00:00:00,000 --> 00:00:02,000\nTest\n", encoding="utf-8")
    voice = SimpleNamespace(
        audio_path=audio,
        captions_path=captions,
        voice="pl-PL-ZofiaNeural",
    )
    monkeypatch.setattr("autopilot.media.render.shutil.which", lambda name: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        assert kwargs["shell"] is False
        assert "-af" in command
        assert any(item.startswith("apad=whole_dur=") for item in command)
        Path(command[-1]).write_bytes(b"m" * 12_000)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("autopilot.media.render.subprocess.run", fake_run)
    result = FFmpegRenderer().render(voice, tmp_path / "render", title="Test Short")
    assert result.video_path.is_file()
    assert result.manifest_path.is_file()
    assert '"width": 1080' in result.manifest_path.read_text(encoding="utf-8")


def test_renderer_builds_multi_scene_filter_graph(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    audio = tmp_path / "voice.mp3"
    captions = tmp_path / "captions.srt"
    image_a = tmp_path / "a.jpg"
    image_b = tmp_path / "b.jpg"
    audio.write_bytes(b"a" * 2048)
    captions.write_text("1\\n00:00:00,000 --> 00:00:02,000\\nTest\\n", encoding="utf-8")
    image_a.write_bytes(b"x" * 100)
    image_b.write_bytes(b"y" * 100)
    voice = SimpleNamespace(audio_path=audio, captions_path=captions, voice="pl-PL-ZofiaNeural")
    assets = [
        VisualAsset(image_a, "https://images.example/a.jpg", "CC BY 4.0", "Creator A", True),
        VisualAsset(image_b, "https://images.example/b.jpg", "CC0", "Creator B", True),
    ]
    monkeypatch.setattr("autopilot.media.render.shutil.which", lambda name: "/usr/bin/ffmpeg")

    def fake_run(command, **kwargs):
        assert kwargs["shell"] is False
        assert "-filter_complex" in command
        graph = command[command.index("-filter_complex") + 1]
        assert "xfade=transition=fade" in graph
        assert "zoompan=" in graph
        assert "FontSize=54" in graph
        assert "concat=n=2" not in graph
        assert "-shortest" not in command
        assert "[vout]" in graph
        Path(command[-1]).write_bytes(b"m" * 12_000)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("autopilot.media.render.subprocess.run", fake_run)
    result = FFmpegRenderer().render(
        voice, tmp_path / "multi", scene_assets=assets, duration_seconds=40
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scene_count"] == 2
    assert len(manifest["visual_assets"]) == 2


def test_renderer_rejects_unconfirmed_scene_asset(tmp_path: Path) -> None:
    image = tmp_path / "scene.jpg"
    image.write_bytes(b"x" * 100)
    asset = VisualAsset(image, "https://images.example/scene.jpg", "CC BY", "Creator", False)
    with pytest.raises(RenderError, match="rights"):
        FFmpegRenderer()._validate_asset(asset)


def test_edge_tts_rejects_audio_far_shorter_than_script_estimate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            pass

        async def save(self, path: str) -> None:
            Path(path).write_bytes(b"x" * 2048)

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    monkeypatch.setattr("autopilot.media.voice.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("autopilot.media.voice.subprocess.run", lambda *a, **k: SimpleNamespace(
        stdout='{"format":{"duration":"8.0"}}'
    ))
    script = SimpleNamespace(
        hook="Look at this.",
        narration="This narration should be much longer than eight seconds. " * 8,
        closing="Tell us what you think.",
        estimated_seconds=40,
    )
    with pytest.raises(VoiceGenerationError, match="much shorter than the script estimate"):
        asyncio.run(EdgeTTSProvider().synthesize(script, tmp_path))
