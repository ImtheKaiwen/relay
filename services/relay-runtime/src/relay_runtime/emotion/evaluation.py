"""Offline evaluation helpers for emotion models (pure functions, no model, no audio persistence).

Used by ``scripts/emotion/evaluate.py`` to score a LOCAL folder of recordings. Metrics are computed
only when ground-truth labels exist; otherwise they are reported as ``NOT_TESTED`` - never invented.
"""

from __future__ import annotations

import csv
import io
import wave
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TARGET_RATE = 16000
UNKNOWN = "unknown"  # prediction slot for files where the model produced no label


class WavError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class WavInfo:
    sample_rate: int
    channels: int
    duration_s: float
    resampled: bool


def read_wav_pcm16_mono_16k(path: Path) -> tuple[bytes, WavInfo]:
    """Read a PCM16 WAV, downmix to mono and linearly resample to 16 kHz (flagged in the report)."""
    try:
        with wave.open(str(path), "rb") as handle:
            rate, channels, width = (
                handle.getframerate(),
                handle.getnchannels(),
                handle.getsampwidth(),
            )
            frames = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError, OSError) as error:
        raise WavError(f"unreadable wav: {type(error).__name__}") from error
    if width != 2:
        raise WavError("only 16-bit PCM wav is supported")
    if channels not in (1, 2) or rate < 8000:
        raise WavError("unsupported channel count or sample rate")
    count = len(frames) // (2 * channels)
    samples = [
        int.from_bytes(frames[i * 2 : i * 2 + 2], "little", signed=True)
        for i in range(count * channels)
    ]
    if channels == 2:
        samples = [(samples[i] + samples[i + 1]) // 2 for i in range(0, len(samples), 2)]
    duration = len(samples) / rate
    resampled = rate != TARGET_RATE
    if resampled and samples:
        out_len = int(len(samples) * TARGET_RATE / rate)
        ratio = rate / TARGET_RATE
        out: list[int] = []
        for i in range(out_len):
            pos = i * ratio
            left = int(pos)
            right = min(left + 1, len(samples) - 1)
            frac = pos - left
            out.append(round(samples[left] * (1 - frac) + samples[right] * frac))
        samples = out
    pcm = b"".join(
        int(max(-32768, min(32767, s))).to_bytes(2, "little", signed=True) for s in samples
    )
    return pcm, WavInfo(rate, channels, duration, resampled)


def file_level_label(window_labels: list[str | None]) -> str | None:
    """Most frequent non-null window label (tie: first seen); None if none had one."""
    counts = Counter(label for label in window_labels if label)
    if not counts:
        return None
    best = max(counts.values())
    for label in window_labels:
        if label and counts[label] == best:
            return label
    return None


def confusion_matrix(
    expected: list[str], predicted: list[str], labels: list[str]
) -> dict[str, dict[str, int]]:
    columns = [*labels, UNKNOWN]
    matrix = {row: dict.fromkeys(columns, 0) for row in labels}
    for want, got in zip(expected, predicted, strict=True):
        if want not in matrix:
            continue  # a label outside the model's classes is reported separately by the caller
        matrix[want][got if got in columns else UNKNOWN] += 1
    return matrix


def macro_f1(expected: list[str], predicted: list[str], labels: list[str]) -> float | None:
    """Macro-F1 over classes present in the ground truth (None without labelled files)."""
    present = [label for label in labels if label in expected]
    if not present:
        return None
    scores: list[float] = []
    for label in present:
        tp = sum(1 for e, p in zip(expected, predicted, strict=True) if e == label and p == label)
        fp = sum(1 for e, p in zip(expected, predicted, strict=True) if e != label and p == label)
        fn = sum(1 for e, p in zip(expected, predicted, strict=True) if e == label and p != label)
        denom = 2 * tp + fp + fn
        scores.append(0.0 if denom == 0 else 2 * tp / denom)
    return sum(scores) / len(scores)


def accuracy(expected: list[str], predicted: list[str]) -> float | None:
    if not expected:
        return None
    return sum(1 for e, p in zip(expected, predicted, strict=True) if e == p) / len(expected)


def load_labels(path: Path) -> dict[str, str]:
    """CSV with header ``file,label`` (+ optional ``speaker``); returns file -> label."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if (
            not reader.fieldnames
            or "file" not in reader.fieldnames
            or "label" not in reader.fieldnames
        ):
            raise ValueError("labels.csv needs the columns: file,label")
        return {row["file"]: row["label"].strip().lower() for row in reader if row["file"]}


def write_rows_csv(rows: list[dict[str, object]]) -> str:
    buffer = io.StringIO()
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return buffer.getvalue()
