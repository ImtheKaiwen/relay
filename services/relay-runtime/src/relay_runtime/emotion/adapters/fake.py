"""Deterministic TEST adapter — not an emotion model.

Labels are opaque test tokens (``test_class_a``...), deliberately *not* real
emotion names, so nothing can mistake this for a classifier. Output is a pure
function of window energy. Usable only in tests and in an explicitly labelled
developer preview (``RELAY_EMOTION_DEV_PREVIEW=1``).
"""

from __future__ import annotations

import asyncio
import struct
from typing import Final

from relay_runtime.emotion.contract import (
    AudioWindow,
    ManifestArtifact,
    ManifestInput,
    ManifestOutput,
    ManifestRights,
    ModelManifest,
    RawInference,
)

TEST_MANIFEST: Final[ModelManifest] = ModelManifest(
    schema_version="1",
    model_id="fake-deterministic-test",
    version="0.0.0-test",
    artifact=ManifestArtifact(path="fake.onnx", sha256="0" * 64, format="onnx", size_bytes=1),
    rights=ManifestRights(
        owner="Relay test suite",
        license="test-only, not distributable",
        redistribution_approved=False,
        evidence_ref=None,
    ),
    input=ManifestInput(
        modality="audio", sample_rate_hz=16000, channels=1, window_ms=1000, hop_ms=500
    ),
    preprocessing_version="test-energy-v1",
    output=ManifestOutput(
        labels=["test_class_a", "test_class_b", "test_class_c"],
        score_semantics="softmax",
        calibration_version=None,
        uncertain_threshold=0.5,
    ),
    runtime="test-fake",
)

SILENCE_RMS: Final[float] = 0.01


class FakeEmotionAdapter:
    def __init__(self, *, delay_s: float = 0.0, fail: bool = False) -> None:
        self._delay = delay_s
        self._fail = fail
        self.calls = 0

    @property
    def manifest(self) -> ModelManifest:
        return TEST_MANIFEST

    async def load(self) -> None:
        if self._fail:
            raise RuntimeError("fake adapter configured to fail")

    async def infer(self, window: AudioWindow) -> RawInference:
        self.calls += 1
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._fail:
            raise RuntimeError("fake inference failure")
        count = len(window.pcm_mono) // 2
        if count == 0:
            return RawInference(None, None, "silence")
        samples = struct.unpack(f"<{count}h", window.pcm_mono[: count * 2])
        rms = (sum(s * s for s in samples) / count) ** 0.5 / 32768.0
        if rms < SILENCE_RMS:
            return RawInference(None, None, "silence")
        labels = TEST_MANIFEST.output.labels
        bucket = min(int(rms * 10), len(labels) - 1)
        return RawInference(labels[bucket], 0.9, "usable")

    async def close(self) -> None:
        return None
