"""Emotion engine contracts with the deterministic TEST adapter (09, EM-T03..T09)."""

from __future__ import annotations

import asyncio
import hashlib
import math
import struct
from pathlib import Path

import pytest
from pydantic import ValidationError

from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.emotion.adapters.fake import TEST_MANIFEST, FakeEmotionAdapter
from relay_runtime.emotion.context_bridge import EmotionContextBridge
from relay_runtime.emotion.contract import (
    ArtifactIntegrityError,
    AudioWindow,
    EmotionMode,
    EmotionObservation,
    ModelManifest,
    ModelState,
    RawInference,
    verify_artifact,
)
from relay_runtime.emotion.engine import (
    CONSENT_VERSION,
    EmotionEngine,
    EmotionEvent,
    ModeRequest,
    PcmWindower,
)
from relay_runtime.emotion.inference import UnavailableAdapter
from relay_runtime.observability.metrics import RuntimeMetrics


class Sink:
    def __init__(self) -> None:
        self.events: list[EmotionEvent] = []

    async def __call__(self, event: EmotionEvent) -> None:
        self.events.append(event)

    def observations(self) -> list[EmotionEvent]:
        return [e for e in self.events if e.kind == "emotion.observation"]


def loud_pcm(ms: int = 1000, amplitude: int = 12000) -> bytes:
    count = 16 * ms
    return struct.pack(f"<{count}h", *([amplitude, -amplitude] * (count // 2)))


def window(turn: int = 1, session: str = "ses-1", pcm: bytes | None = None) -> AudioWindow:
    return AudioWindow(session, turn, 0, 1000, pcm if pcm is not None else loud_pcm())


VISUAL = ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, True, False)
OFF = ModeRequest(EmotionMode.OFF, CONSENT_VERSION, False, False)


async def settle(engine: EmotionEngine, predicate, timeout: float = 1.0) -> None:  # type: ignore[no-untyped-def]
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.005)


async def test_default_off_never_infers_or_publishes() -> None:
    adapter = FakeEmotionAdapter()
    sink = Sink()
    engine = EmotionEngine(lambda: adapter, sink, source="test_fake_adapter")
    engine.bind_session("ses-1", 1)
    assert engine.mode is EmotionMode.OFF
    for _ in range(20):
        assert engine.submit(window()) is False
    await asyncio.sleep(0.05)
    assert adapter.calls == 0
    assert engine.inferences_started == 0
    assert sink.observations() == []
    assert engine.windows_dropped_off == 20


async def test_visual_only_requires_explicit_consent() -> None:
    engine = EmotionEngine(FakeEmotionAdapter, Sink(), source="test_fake_adapter")
    result = await engine.set_mode(
        ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, False, False)
    )
    assert result.error is ErrorCode.EMOTION_CONSENT_REQUIRED
    result = await engine.set_mode(ModeRequest(EmotionMode.VISUAL_ONLY, "old-version", True, False))
    assert result.error is ErrorCode.EMOTION_CONSENT_REQUIRED
    assert engine.mode is EmotionMode.OFF


async def test_adaptive_is_blocked_and_keeps_current_mode() -> None:
    engine = EmotionEngine(FakeEmotionAdapter, Sink(), source="test_fake_adapter")
    await engine.set_mode(VISUAL)
    result = await engine.set_mode(ModeRequest(EmotionMode.ADAPTIVE, CONSENT_VERSION, True, True))
    assert result.ok is False
    assert result.error is ErrorCode.EMOTION_MODE_BLOCKED
    assert engine.mode is EmotionMode.VISUAL_ONLY
    await engine.close()


async def test_visual_only_produces_bounded_observations() -> None:
    sink = Sink()
    engine = EmotionEngine(
        FakeEmotionAdapter, sink, source="test_fake_adapter", ui_min_interval_s=0.0
    )
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    assert engine.model_state is ModelState.READY
    assert engine.submit(window())
    await settle(engine, lambda: len(sink.observations()) == 1)
    payload = sink.observations()[0].payload
    assert payload["label"] in TEST_MANIFEST.output.labels
    assert payload["source"] == "test_fake_adapter"
    assert payload["confidence"] is None  # uncalibrated: hidden from UI
    assert payload["confidence_kind"] == "uncalibrated_model_score"
    await engine.close()


async def test_silence_is_uncertain_not_a_forced_label() -> None:
    sink = Sink()
    engine = EmotionEngine(
        FakeEmotionAdapter, sink, source="test_fake_adapter", ui_min_interval_s=0
    )
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    engine.submit(window(pcm=b"\x00\x00" * 16000))
    await settle(engine, lambda: len(sink.observations()) == 1)
    payload = sink.observations()[0].payload
    assert payload["label"] is None and payload["uncertain"] is True
    assert payload["quality"] == "silence"
    await engine.close()


async def test_queue_is_bounded_drop_oldest() -> None:
    adapter = FakeEmotionAdapter(delay_s=0.2)
    engine = EmotionEngine(lambda: adapter, Sink(), source="test_fake_adapter", queue_size=2)
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    for _ in range(50):
        engine.submit(window())
    assert engine.queue_depth <= 2
    assert engine.windows_dropped_overflow >= 47
    await engine.close()


async def test_revoke_during_inference_discards_result() -> None:
    sink = Sink()
    adapter = FakeEmotionAdapter(delay_s=0.1)
    engine = EmotionEngine(lambda: adapter, sink, source="test_fake_adapter", ui_min_interval_s=0)
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    engine.submit(window())
    await settle(engine, lambda: engine.inferences_started == 1)
    await engine.set_mode(OFF)  # revoke while inference is running
    await asyncio.sleep(0.2)
    assert sink.observations() == []
    assert engine.queue_depth == 0
    assert engine.model_state is ModelState.OFF


async def test_stale_turn_windows_are_dropped() -> None:
    sink = Sink()
    engine = EmotionEngine(
        FakeEmotionAdapter, sink, source="test_fake_adapter", ui_min_interval_s=0
    )
    engine.bind_session("ses-1", 2)
    await engine.set_mode(VISUAL)
    assert engine.submit(window(turn=1)) is False
    assert engine.submit(window(session="ses-OTHER", turn=2)) is False
    assert engine.windows_dropped_stale == 2
    await engine.close()


async def test_failures_degrade_only_emotion() -> None:
    sink = Sink()
    adapter = FakeEmotionAdapter()
    engine = EmotionEngine(
        lambda: adapter, sink, source="test_fake_adapter", max_consecutive_failures=2
    )
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    adapter._fail = True  # simulate a crashing model after load
    engine.submit(window())
    await settle(engine, lambda: engine.model_state is ModelState.DEGRADED)
    engine.submit(window())
    await settle(engine, lambda: engine.model_state is ModelState.ERROR)
    await engine.close()


async def test_timeout_is_a_failure_not_a_hang() -> None:
    adapter = FakeEmotionAdapter(delay_s=1.0)
    engine = EmotionEngine(
        lambda: adapter, Sink(), source="test_fake_adapter", inference_timeout_s=0.05
    )
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    engine.submit(window())
    await settle(engine, lambda: engine.model_state is ModelState.DEGRADED)
    await engine.close()


async def test_missing_model_reports_unavailable() -> None:
    sink = Sink()
    engine = EmotionEngine(UnavailableAdapter, sink)
    result = await engine.set_mode(VISUAL)
    assert result.ok  # consent recorded; analysis honestly unavailable
    assert engine.model_state is ModelState.UNAVAILABLE
    assert engine.status_payload()["reason"] == "MODEL_NOT_PROVIDED"
    assert engine.submit(window()) is False


async def test_labels_outside_manifest_and_bad_scores_are_never_published() -> None:
    sink = Sink()

    class Rogue(FakeEmotionAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.outputs = [
                RawInference("frustrated", 0.99, "usable"),
                RawInference("test_class_a", math.nan, "usable"),
            ]

        async def infer(self, window: AudioWindow) -> RawInference:
            return self.outputs.pop(0)

    engine = EmotionEngine(Rogue, sink, source="test_fake_adapter", ui_min_interval_s=0)
    engine.bind_session("ses-1", 1)
    await engine.set_mode(VISUAL)
    engine.submit(window())
    await settle(engine, lambda: engine.inferences_started == 1)
    await settle(engine, lambda: len(sink.observations()) == 1)
    assert sink.observations()[0].payload["label"] is None  # invented label suppressed
    engine.submit(window())
    await settle(engine, lambda: engine.inferences_started == 2)
    await asyncio.sleep(0.05)
    assert len(sink.observations()) == 1  # NaN score rejected outright
    await engine.close()


def test_observation_rejects_invalid_values() -> None:
    base = dict(
        session_id="s",
        turn_id=1,
        label=None,
        confidence_kind="uncalibrated_model_score",
        quality="usable",
        model_id="m",
        model_version="v",
        source="test_fake_adapter",
        latency_ms=1.0,
    )
    with pytest.raises(ValueError):
        EmotionObservation(score=float("inf"), start_mono_ms=0, end_mono_ms=1, **base)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        EmotionObservation(score=1.5, start_mono_ms=0, end_mono_ms=1, **base)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        EmotionObservation(score=0.5, start_mono_ms=5, end_mono_ms=5, **base)  # type: ignore[arg-type]


# ------------------------------------------------------------------ manifest / supply chain
def _manifest_dict(**overrides: object) -> dict[str, object]:
    data = TEST_MANIFEST.model_dump()
    data.update(overrides)
    return data


@pytest.mark.security
@pytest.mark.parametrize("version", ["TBD", "TO_BE_FILLED", "", "placeholder"])
def test_manifest_rejects_placeholders(version: str) -> None:
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_manifest_dict(version=version))


@pytest.mark.security
@pytest.mark.parametrize(
    "artifact",
    [
        {"path": "model.pt", "sha256": "a" * 64, "format": "onnx", "size_bytes": 1},
        {"path": "model.onnx", "sha256": "a" * 64, "format": "pickle", "size_bytes": 1},
        {"path": "../escape.onnx", "sha256": "a" * 64, "format": "onnx", "size_bytes": 1},
        {"path": "C:/abs.onnx", "sha256": "a" * 64, "format": "onnx", "size_bytes": 1},
        {"path": "model.onnx", "sha256": "TO_BE_COMPUTED", "format": "onnx", "size_bytes": 1},
    ],
)
def test_manifest_rejects_unsafe_artifacts(artifact: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_manifest_dict(artifact=artifact))


def test_manifest_audio_requires_framing_and_labels_unique() -> None:
    inp = TEST_MANIFEST.input.model_dump() | {"sample_rate_hz": None}
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_manifest_dict(input=inp))
    out = TEST_MANIFEST.output.model_dump() | {"labels": ["a", "a"]}
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_manifest_dict(output=out))


def test_release_gate_requires_rights_evidence() -> None:
    assert TEST_MANIFEST.release_ready is False


@pytest.mark.security
def test_verify_artifact_detects_tampering(tmp_path: Path) -> None:
    blob = b"not-a-real-model"
    (tmp_path / "m.onnx").write_bytes(blob)
    good = ModelManifest.model_validate(
        _manifest_dict(
            artifact={
                "path": "m.onnx",
                "sha256": hashlib.sha256(blob).hexdigest(),
                "format": "onnx",
                "size_bytes": len(blob),
            }
        )
    )
    assert verify_artifact(good, tmp_path).name == "m.onnx"
    (tmp_path / "m.onnx").write_bytes(b"not-a-real-modeX")
    with pytest.raises(ArtifactIntegrityError):
        verify_artifact(good, tmp_path)


# ------------------------------------------------------------------ context bridge
def _obs(label: str | None = "test_class_a", turn: int = 1) -> EmotionObservation:
    return EmotionObservation(
        session_id="ses-1",
        turn_id=turn,
        label=label,
        score=0.9,
        confidence_kind="uncalibrated_model_score",
        quality="usable",
        model_id="m",
        model_version="v",
        source="test_fake_adapter",
        start_mono_ms=0,
        end_mono_ms=1000,
        latency_ms=1.0,
    )


@pytest.mark.security
@pytest.mark.parametrize(
    ("mode", "consent", "verified", "supported", "obs", "turn", "age", "reason"),
    [
        (EmotionMode.OFF, True, True, True, _obs(), 1, 0.0, "CONSENT_OR_MODE"),
        (EmotionMode.VISUAL_ONLY, True, True, True, _obs(), 1, 0.0, "CONSENT_OR_MODE"),
        (EmotionMode.ADAPTIVE, False, True, True, _obs(), 1, 0.0, "CONSENT_OR_MODE"),
        (EmotionMode.ADAPTIVE, True, False, True, _obs(), 1, 0.0, "MODEL_NOT_VERIFIED"),
        (EmotionMode.ADAPTIVE, True, True, True, _obs(None), 1, 0.0, "INSUFFICIENT_EVIDENCE"),
        (EmotionMode.ADAPTIVE, True, True, True, _obs(turn=1), 2, 0.0, "STALE_TURN"),
        (EmotionMode.ADAPTIVE, True, True, True, _obs(), 1, 60.0, "STALE_OBSERVATION"),
        (EmotionMode.ADAPTIVE, True, True, False, _obs(), 1, 0.0, "PROVIDER_CONTEXT_UNSUPPORTED"),
    ],
)
def test_context_bridge_fails_closed(
    mode: EmotionMode,
    consent: bool,
    verified: bool,
    supported: bool,
    obs: EmotionObservation,
    turn: int,
    age: float,
    reason: str,
) -> None:
    decision = EmotionContextBridge().evaluate(
        obs,
        mode=mode,
        share_consent=consent,
        model_verified=verified,
        provider_supports_context=supported,
        current_session="ses-1",
        current_turn=turn,
        observed_at_monotonic=0.0,
        now_monotonic=age,
    )
    assert decision.applied is False
    assert decision.reason_code == reason
    assert decision.context is None


def test_context_bridge_applies_once_per_turn_with_fixed_template() -> None:
    bridge = EmotionContextBridge()
    kwargs = dict(
        mode=EmotionMode.ADAPTIVE,
        share_consent=True,
        model_verified=True,
        provider_supports_context=True,
        current_session="ses-1",
        current_turn=1,
        observed_at_monotonic=0.0,
        now_monotonic=0.1,
    )
    first = bridge.evaluate(_obs(), **kwargs)  # type: ignore[arg-type]
    assert first.applied and first.context is not None
    assert "do not infer" in str(first.context["inference"])
    assert bridge.evaluate(_obs(), **kwargs).reason_code == "ALREADY_APPLIED"  # type: ignore[arg-type]


def test_windower_bounds_memory_and_emits_windows() -> None:
    windower = PcmWindower(sample_rate_hz=16000, window_ms=1000, hop_ms=500)
    frame = b"\x01\x00" * 320  # 20 ms
    windows = [
        w
        for i in range(100)
        if (w := windower.push(frame, timestamp_ms=i * 20, session_id="s", turn_id=1)) is not None
    ]
    assert len(windows) == 3  # 2 s audio, 1 s window, 0.5 s hop
    assert all(len(w.pcm_mono) == 32000 for w in windows)


def test_metrics_report_unavailable_without_samples() -> None:
    snapshot = RuntimeMetrics().snapshot()
    assert snapshot["emotion_inference"] == {
        "available": False,
        "count": 0,
        "p50_ms": None,
        "p95_ms": None,
        "max_ms": None,
    }
    assert snapshot["outbound_emotion_context"] == 0
