"""Latency / CPU / RAM of the SER adapter for several hop (stride) and thread settings, local only.

    uv run --project services/relay-runtime python scripts/emotion/measure_adapter.py <model_dir> \
        [--hops 500,1000] [--threads 1,2] [--steps 120]

Each configuration spawns a fresh worker, replays the model's sample recordings as real windows and
prints p50/p95/max inference latency, worker CPU as a share of one core per second of audio, and RSS.
Numbers depend heavily on machine load: run on an idle machine, plugged in, and repeat.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time
import wave
from pathlib import Path

import psutil

from relay_runtime.emotion.adapters.ser_v5 import SerV5Adapter
from relay_runtime.emotion.contract import AudioWindow

SR = 16000


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def load_audio(model_dir: Path) -> bytes:
    chunks = []
    for path in sorted((model_dir / "ser/demo/samples").glob("*.wav")):
        with wave.open(str(path)) as handle:
            chunks.append(handle.readframes(handle.getnframes()))
    return b"".join(chunks)


async def run(model_dir: Path, hop_ms: int, threads: int, steps: int, audio: bytes) -> str:
    adapter = SerV5Adapter(model_dir, hop_ms=hop_ms, threads=threads)
    started = time.perf_counter()
    await adapter.load()
    load_ms = (time.perf_counter() - started) * 1000
    proc = adapter._proc  # noqa: SLF001
    assert proc is not None
    root = psutil.Process(proc.pid)
    tree = [root, *root.children(recursive=True)]
    cpu0 = sum(sum(p.cpu_times()[:2]) for p in tree)
    window_bytes, hop_bytes = 3 * SR * 2, hop_ms * SR * 2 // 1000
    latencies: list[float] = []
    offset = 0
    for step in range(steps):
        if offset + window_bytes > len(audio):
            offset = 0
        chunk = audio[offset : offset + window_bytes]
        t0 = time.perf_counter()
        await adapter.infer(
            AudioWindow("m", 1, step * hop_ms, step * hop_ms + 3000, chunk)
        )
        latencies.append((time.perf_counter() - t0) * 1000)
        offset += hop_bytes
    cpu = sum(sum(p.cpu_times()[:2]) for p in tree) - cpu0
    rss = sum(p.memory_info().rss for p in tree) / 2**20
    await adapter.close()
    warm = latencies[1:]
    audio_s = steps * hop_ms / 1000
    return (
        f"hop={hop_ms} ms threads={threads} n={len(warm)} load={load_ms:.0f} ms "
        f"first={latencies[0]:.0f} ms p50={statistics.median(warm):.0f} p95={pct(warm, 0.95):.0f} "
        f"max={max(warm):.0f} ms | CPU {100 * cpu / audio_s:.0f}% of a core per audio second | "
        f"RSS {rss:.0f} MiB"
    )


async def main_async(args: argparse.Namespace) -> None:
    model_dir = Path(args.model_dir)
    audio = load_audio(model_dir)
    for hop in (int(x) for x in args.hops.split(",")):
        for threads in (int(x) for x in args.threads.split(",")):
            print(await run(model_dir, hop, threads, args.steps, audio), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("--hops", default="500,1000")
    parser.add_argument("--threads", default="1")
    parser.add_argument("--steps", type=int, default=120)
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
