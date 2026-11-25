"""Evaluation helpers: metrics are computed only from real labels; bad input never crashes."""

from __future__ import annotations

import importlib.util
import struct
import wave
from pathlib import Path

import pytest

from relay_runtime.emotion.adapters.ser_v5 import LABELS
from relay_runtime.emotion.evaluation import (
    WavError,
    accuracy,
    confusion_matrix,
    file_level_label,
    load_labels,
    macro_f1,
    read_wav_pcm16_mono_16k,
)

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "emotion" / "evaluate.py"


def write_wav(path: Path, rate: int, channels: int, seconds: float, amplitude: int = 3000) -> None:
    count = int(rate * seconds)
    frames = struct.pack(
        f"<{count * channels}h", *([amplitude, -amplitude] * (count * channels // 2))
    )
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames)


def test_wav_is_downmixed_and_resampled_to_16k_mono_and_flagged(tmp_path: Path) -> None:
    path = tmp_path / "a.wav"
    write_wav(path, 44100, 2, 1.0)
    pcm, info = read_wav_pcm16_mono_16k(path)
    assert info.resampled and info.sample_rate == 44100 and info.channels == 2
    assert abs(len(pcm) // 2 - 16000) <= 1
    native = tmp_path / "b.wav"
    write_wav(native, 16000, 1, 0.5)
    assert read_wav_pcm16_mono_16k(native)[1].resampled is False


def test_bad_wav_files_raise_a_clean_error(tmp_path: Path) -> None:
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"not a wav")
    with pytest.raises(WavError):
        read_wav_pcm16_mono_16k(junk)
    eight_bit = tmp_path / "u8.wav"
    with wave.open(str(eight_bit), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(1)
        handle.setframerate(16000)
        handle.writeframes(b"\x80" * 100)
    with pytest.raises(WavError):
        read_wav_pcm16_mono_16k(eight_bit)


def test_metrics_match_hand_computed_values() -> None:
    expected = ["happy", "happy", "sad", "sad", "neutral"]
    predicted = ["happy", "sad", "sad", "sad", "unknown"]
    labels = list(LABELS)
    assert accuracy(expected, predicted) == pytest.approx(3 / 5)
    # happy: tp1 fp0 fn1 -> 2/3 ; sad: tp2 fp1 fn0 -> 0.8 ; neutral: tp0 -> 0
    assert macro_f1(expected, predicted, labels) == pytest.approx((2 / 3 + 0.8 + 0.0) / 3)
    matrix = confusion_matrix(expected, predicted, labels)
    assert matrix["happy"]["happy"] == 1 and matrix["happy"]["sad"] == 1
    assert matrix["neutral"]["unknown"] == 1


def test_no_labels_means_no_numbers() -> None:
    assert accuracy([], []) is None
    assert macro_f1([], [], list(LABELS)) is None


def test_file_level_label_is_the_most_frequent_non_null_window_label() -> None:
    assert file_level_label([None, "sad", "happy", "sad"]) == "sad"
    assert file_level_label([None, None]) is None
    assert file_level_label(["happy", "sad"]) == "happy"  # tie -> first seen


def test_labels_csv_requires_columns(tmp_path: Path) -> None:
    good = tmp_path / "labels.csv"
    good.write_text("file,label,speaker\na.wav,Happy,s1\n", encoding="utf-8")
    assert load_labels(good) == {"a.wav": "happy"}
    bad = tmp_path / "bad.csv"
    bad.write_text("name,emotion\na.wav,happy\n", encoding="utf-8")
    with pytest.raises(ValueError, match="file,label"):
        load_labels(bad)


def _script():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("emotion_evaluate", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(expected: str, predicted: str, error: str = "") -> dict[str, object]:
    return {"expected": expected, "predicted": predicted, "error": error}


def test_summary_reports_not_tested_without_enough_labels() -> None:
    summarize = _script().summarize
    assert summarize([_row("", "happy")], {})["metrics"] == "NOT_TESTED"
    assert summarize([_row("happy", "happy"), _row("happy", "sad")], {})["metrics"] == "NOT_TESTED"
    unknown = summarize([_row("kızgın", "angry"), _row("neutral", "neutral")], {})
    assert unknown["metrics"] == "NOT_TESTED" and "outside the model classes" in unknown["note"]


def test_summary_computes_metrics_only_with_two_or_more_real_classes() -> None:
    summarize = _script().summarize
    rows = [_row("happy", "happy"), _row("sad", "sad"), _row("sad", "happy"), _row("sad", "", "X")]
    result = summarize(rows, {})
    assert result["files_error"] == 1 and result["metrics"]["n"] == 3
    assert result["metrics"]["accuracy"] == pytest.approx(2 / 3, abs=1e-3)
