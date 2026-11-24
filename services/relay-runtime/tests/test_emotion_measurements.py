"""Real-model measurements for the SER v5 worker next to the Gateway voice path (local only).

Needs the model folder (RELAY_EMOTION_MODEL_DIR) and ``-m measure``; never runs in CI. The OpenAI
server is the loopback mock (no network, no key, no cost). Numbers describe THIS machine and the
printed sample counts only; they are not a benchmark.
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
from relay_runtime.emotion.contract import AudioWindow, EmotionMode
from relay_runtime.emotion.engine import CONSENT_VERSION, EmotionEngine, EmotionEvent, ModeRequest
from tests.mock_openai import MockRealtimeServer
from tests.test_gateway_live_integration import LiveHarness, mic_frame

MODEL_DIR = os.environ.get("RELAY_EMOTION_MODEL_DIR")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.measure,
    pytest.mark.real_model,
    pytest.mark.skipif(
        not MODEL_DIR or not Path(MODEL_DIR).is_dir(), reason="local SER model folder not available"
    ),
]
SR = 16000
HOP_MS = int(os.environ.get("RELAY_EMOTION_HOP_MS", "1000"))
FRAME_SAMPLES = SR * 20 // 1000  # 20 ms
VISUAL = ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, True, False)


def _pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def _audio() -> bytes:
    assert MODEL_DIR is not None
    chunks: list[bytes] = []
    for path in sorted((Path(MODEL_DIR) / "ser/demo/samples").glob("*.wav")):
        with wave.open(str(path)) as handle:
            chunks.append(handle.readframes(handle.getnframes()))
    return b"".join(chunks)


class _Tree:
    """Worker + children: the venv ``python.exe`` is a launcher that spawns the real interpreter."""

    def __init__(self, adapter: SerV5Adapter) -> None:
        proc = adapter._proc
        assert proc is not None
        self._root = psutil.Process(proc.pid)

    def _all(self) -> list[psutil.Process]:
        return [self._root, *self._root.children(recursive=True)]

    def rss_mib(self) -> float:
        return sum(p.memory_info().rss for p in self._all()) / 2**20

    def cpu_s(self) -> float:
        return sum(sum(p.cpu_times()[:2]) for p in self._all())


async def test_adapter_latency_cpu_ram_and_long_run_stability() -> None:
    assert MODEL_DIR is not None
    started = time.perf_counter()
    adapter = SerV5Adapter(Path(MODEL_DIR), hop_ms=HOP_MS)
    await adapter.load()
    load_total_ms = (time.perf_counter() - started) * 1000
    worker = _Tree(adapter)
    rss_loaded = worker.rss_mib()
    audio = _audio()
    window_bytes, hop_bytes = 3 * SR * 2, HOP_MS * SR * 2 // 1000
    cpu0 = worker.cpu_s()
    wall0 = time.perf_counter()
    latencies: list[float] = []
    rss_samples: list[float] = []
    offset = 0
    for step in range(400):
        if offset + window_bytes > len(audio):
            offset = 0
        t0 = time.perf_counter()
        await adapter.infer(
            AudioWindow(
                "s", 1, step * 500, step * 500 + 3000, audio[offset : offset + window_bytes]
            )
        )
        latencies.append((time.perf_counter() - t0) * 1000)
        offset += hop_bytes
        if (step + 1) % 50 == 0:
            rss_samples.append(worker.rss_mib())
    wall = time.perf_counter() - wall0
    cpu = worker.cpu_s() - cpu0
    warm = latencies[1:]
    print(f"\nload verify+spawn+warmup: total={load_total_ms:.0f} ms, worker={adapter.load_ms} ms")
    print(f"first inference: {latencies[0]:.0f} ms")
    print(
        f"warm inference: n={len(warm)} p50={statistics.median(warm):.0f} "
        f"p95={_pct(warm, 0.95):.0f} max={max(warm):.0f} ms (hop budget {HOP_MS} ms)"
    )
    print(
        f"worker RSS: loaded={rss_loaded:.0f} MiB; every 50 steps={[round(x) for x in rss_samples]}"
    )
    print(f"worker CPU: {cpu:.1f} s in {wall:.1f} s wall = {100 * cpu / wall:.0f}% of one core")
    await adapter.close()
    assert rss_samples[-1] < rss_samples[0] * 1.25  # no unbounded growth over 400 steps


async def _stream(tmp_path: Path, with_emotion: bool, seconds: int = 20) -> dict[str, Any]:
    server = MockRealtimeServer()
    await server.start()
    engine: EmotionEngine | None = None
    if with_emotion:
        assert MODEL_DIR is not None
        model_dir = Path(MODEL_DIR)

        async def sink(_: EmotionEvent) -> None:
            return None

        engine = EmotionEngine(
            lambda: SerV5Adapter(model_dir, hop_ms=HOP_MS),
            sink,
            source="local_emotion_model",
            inference_timeout_s=2.0,
            load_timeout_s=60.0,
        )
    h = LiveHarness(tmp_path, server, emotion=engine)
    await h.session.start()
    if engine is not None:
        await engine.set_mode(VISUAL)
        assert engine.model_state.value == "ready", engine.model_state
    async with asyncio.timeout(10):
        while not server.of("session.update"):
            await asyncio.sleep(0.01)
    audio = _audio()
    before = len(server.received)
    pushed: list[float] = []
    max_depth = 0
    t0 = time.perf_counter()
    frames = seconds * 50
    for i in range(frames):
        offset = (i * FRAME_SAMPLES * 2) % (len(audio) - FRAME_SAMPLES * 2)
        frame = dataclasses.replace(
            mic_frame(i), payload=audio[offset : offset + FRAME_SAMPLES * 2]
        )
        pushed.append(time.perf_counter())
        h.session.push_audio(frame)
        if engine is not None:
            max_depth = max(max_depth, engine.queue_depth)
        await asyncio.sleep(max(0.0, t0 + (i + 1) * 0.02 - time.perf_counter()))
    await asyncio.sleep(0.5)
    appends = [
        server.received_at[j]
        for j in range(before, len(server.received))
        if server.received[j].get("type") == "input_audio_buffer.append"
    ]
    result: dict[str, Any] = {
        "frames_pushed": frames,
        "frames_at_provider": len(appends),
        "delay_ms": [(a - p) * 1000 for a, p in zip(appends, pushed, strict=False)],
        "inbound_dropped": h.metrics.inbound_audio_dropped,
        "max_queue_depth": max_depth,
    }
    if engine is not None:
        result.update(
            windows_submitted=engine.windows_submitted,
            windows_dropped_overflow=engine.windows_dropped_overflow,
            inferences_started=engine.inferences_started,
            model_state=engine.model_state.value,
        )
    await h.session.stop("measure")
    await (engine or h.emotion).close()
    h.repo.close()
    await server.close()
    return result


async def test_voice_path_with_and_without_emotion_on_same_audio(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    off = await _stream(tmp_path / "a", with_emotion=False)
    on = await _stream(tmp_path / "b", with_emotion=True)
    for name, res in (("emotion OFF", off), ("emotion ON (real SER v5)", on)):
        delays = res["delay_ms"]
        assert delays
        print(
            f"{name}: pushed={res['frames_pushed']} at_provider={res['frames_at_provider']} "
            f"dropped_inbound={res['inbound_dropped']} delay p50={statistics.median(delays):.2f} "
            f"p95={_pct(delays, 0.95):.2f} max={max(delays):.2f} ms (n={len(delays)})"
        )
    print({k: v for k, v in on.items() if k != "delay_ms"})
    assert on["frames_at_provider"] == on["frames_pushed"]
