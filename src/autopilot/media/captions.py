"""Readable SRT caption generation with explicitly estimated timing."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Caption:
    start_seconds: float
    end_seconds: float
    text: str


def _timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def build_captions(text: str, duration_seconds: float, *, max_chars: int = 72) -> tuple[Caption, ...]:
    """Split narration into short readable chunks; timing is an estimate, not word alignment."""
    if duration_seconds <= 0 or max_chars < 20:
        raise ValueError("Duration must be positive and max_chars at least 20.")
    normalized = " ".join(text.split())
    if not normalized:
        raise ValueError("Caption text cannot be empty.")

    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    chunks: list[str] = []
    for sentence in sentences:
        words = sentence.split()
        current: list[str] = []
        for word in words:
            candidate = " ".join((*current, word))
            if current and len(candidate) > max_chars:
                chunks.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            chunks.append(" ".join(current))

    weights = [max(1, len(chunk)) for chunk in chunks]
    total_weight = sum(weights)
    captions: list[Caption] = []
    cursor = 0.0
    for index, (chunk, weight) in enumerate(zip(chunks, weights, strict=True)):
        end = duration_seconds if index == len(chunks) - 1 else cursor + duration_seconds * weight / total_weight
        captions.append(Caption(cursor, end, chunk))
        cursor = end
    return tuple(captions)


def write_srt(captions: tuple[Caption, ...], path: Path) -> Path:
    if not captions:
        raise ValueError("At least one caption is required.")
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = [
        f"{index}\n{_timestamp(item.start_seconds)} --> {_timestamp(item.end_seconds)}\n{item.text}"
        for index, item in enumerate(captions, start=1)
    ]
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return path
