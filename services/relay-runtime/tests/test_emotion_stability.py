"""Long real-time run: Gateway voice path + real SER worker (local only, ``-m measure``).

Duration: RELAY_STABILITY_SECONDS (default 120; use 600-1800 for the 10-30 minute check).
OpenAI is the loopback mock (no network, no key, no cost): latency here is LOCAL transport only and
says nothing about real OpenAI or end-to-end conversational latency.
"""

from __future__ import annotations

import asyncio
import dataclasses
import os
import statistics
import time
import wave
from pathlib import Path
from typing import Any

import psutil
import pytest

from relay_runtime.emotion.adapters.ser_v5 import SerV5Adapter
from relay_runtime.emotion.contract import EmotionMode
from relay_runtime.emotion.engine import CONSENT_VERSION, EmotionEngine, EmotionEvent, ModeRequest
from tests.mock_openai import MockRealtimeServer
from tests.test_gateway_live_integration import LiveHarness, mic_frame

MODEL_DIR = os.environ.get("RELAY_EMOTION_MODEL_DIR")
SECONDS = int(os.environ.get("RELAY_STABILITY_SECONDS", "120"))
HOP_MS = int(os.environ.get("RELAY_EMOTION_HOP_MS", "1000"))
pytestmark = [
    pytest.mark.integration,
    pytest.mark.measure,
    pytest.mark.real_model,
    pytest.mark.skipif(
        not MODEL_DIR or not Path(MODEL_DIR).is_dir(), reason="local SER model folder not available"
    ),
]
FRAME_SAMPLES = 320
VISUAL = ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, True, False)


def _pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def _audio() -> bytes:
    assert MODEL_DIR is not None
    chunks = []
    for path in sorted((Path(MODEL_DIR) / "ser/demo/samples").glob("*.wav")):
        with wave.open(str(path)) as handle:
            chunks.append(handle.readframes(handle.getnframes()))
    return b"".join(chunks)


async def test_long_run_voice_plus_emotion_is_stable(tmp_path: Path) -> None:
    assert MODEL_DIR is not None
    model_dir = Path(MODEL_DIR)
    server = MockRealtimeServer(tool=None)
    await server.start()
    ages: list[float] = []
    clock0 = 0.0
    adapters: list[SerV5Adapter] = []

    statuses: list[tuple[int, str, str | None]] = []

    async def sink(event: EmotionEvent) -> None:
        if event.kind == "emotion.status":
            elapsed = round(time.perf_counter() - clock0)
            statuses.append((elapsed, event.payload["model_state"], event.payload["reason"]))
        if event.kind == "emotion.observation":
            end_ms = event.payload["capture_window"]["end_monotonic_ms"]
            ages.append((time.perf_counter() - clock0) * 1000 - end_ms)

    def factory() -> SerV5Adapter:
        adapter = SerV5Adapter(model_dir, hop_ms=HOP_MS)
        adapters.append(adapter)
        return adapter

    engine = EmotionEngine(
        factory,
        sink,
        source="local_emotion_model",
        inference_timeout_s=3.0,
        load_timeout_s=60.0,
        ui_min_interval_s=0.0,
    )
    h = LiveHarness(tmp_path, server, emotion=engine)
    await h.session.start()
    await engine.set_mode(VISUAL)
    assert engine.model_state.value == "ready"
    async with asyncio.timeout(10):
        while not server.of("session.update"):
            await asyncio.sleep(0.01)
    audio = _audio()
    appended_total = 0
    me = psutil.Process()
    worker = psutil.Process(adapters[0]._proc.pid)  # type: ignore[union-attr]
    rss_series: list[tuple[int, float, float]] = []
    gaps: list[float] = []
    frames = SECONDS * 50
    clock0 = t0 = time.perf_counter()
    last = t0
    max_depth = 0
    for i in range(frames):
        offset = (i * FRAME_SAMPLES * 2) % (len(audio) - FRAME_SAMPLES * 2)
        frame = dataclasses.replace(
            mic_frame(i),
            payload=audio[offset : offset + FRAME_SAMPLES * 2],
            timestamp_ms=i * 20,
        )
        now = time.perf_counter()
        gaps.append((now - last) * 1000)  # scheduling jitter of the feeder (nominal 20 ms)
        last = now
        h.session.push_audio(frame)
        max_depth = max(max_depth, engine.queue_depth)
        if i and i % 250 == 0:  # the mock keeps every received event: count, then drop them
            appended_total += sum(
                1 for e in server.received if e["type"] == "input_audio_buffer.append"
            )
            server.received.clear()
            server.received_at.clear()
        if i and i % (50 * 30) == 0:  # every 30 s
            tree = [worker, *worker.children(recursive=True)]
            rss_series.append(
                (
                    i // 50,
                    me.memory_info().rss / 2**20,
                    sum(p.memory_info().rss for p in tree) / 2**20,
                )
            )
        await asyncio.sleep(max(0.0, t0 + (i + 1) * 0.02 - time.perf_counter()))
    await asyncio.sleep(1.0)
    appended = appended_total + sum(
        1 for e in server.received if e["type"] == "input_audio_buffer.append"
    )
    final_state = engine.model_state.value
    summary: dict[str, Any] = {
        "seconds": SECONDS,
        "hop_ms": HOP_MS,
        "frames_pushed": frames,
        "frames_at_provider": appended,
        "inbound_dropped": h.metrics.inbound_audio_dropped,
        "windows_submitted": engine.windows_submitted,
        "windows_dropped_overflow": engine.windows_dropped_overflow,
        "inferences": engine.inferences_started,
        "observations": engine.observations_published,
        "max_queue_depth": max_depth,
        "model_state": final_state,
        "status_transitions": statuses,
        "feeder_gap_ms_p50_p95_max": (
            round(statistics.median(gaps), 2),
            round(_pct(gaps, 0.95), 2),
            round(max(gaps), 2),
        ),
        "obs_age_ms_p50_p95_max": (
            round(statistics.median(ages)),
            round(_pct(ages, 0.95)),
            round(max(ages)),
        )
        if ages
        else None,
        "emotion_inference_summary": h.metrics.emotion_inference.summary(),
        "rss_mib_python_and_worker_tree_every_30s": rss_series,
    }
    print("\nSTABILITY", summary)
    await h.session.stop("measure")
    await engine.close()
    h.repo.close()
    await server.close()
    assert appended == frames
    assert summary["inbound_dropped"] == 0
    assert final_state in {"ready", "degraded"}, statuses
    if len(rss_series) >= 3:
        assert rss_series[-1][1] < rss_series[0][1] * 1.3  # Python process: no runaway growth
        assert rss_series[-1][2] < rss_series[0][2] * 1.3  # worker tree: no runaway growth
