"""Per-stage timing of one SER v5 decision step (VAD / model / prosody / rest), local only.

    uv run --project services/relay-runtime python scripts/emotion/profile_steps.py <model_dir> [--threads N] [--steps N]

Imports the model folder's Python (after the reviewed-hash gate) in THIS process, so run it only on a
verified local folder. It wraps the vendor functions with timers and does not change any result.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
import wave
from pathlib import Path

from relay_runtime.emotion.adapters.ser_v5 import verify_model_dir


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--steps", type=int, default=200)
    args = parser.parse_args()
    model_dir = verify_model_dir(Path(args.model_dir))
    sys.path.insert(0, str(model_dir))
    import numpy as np  # noqa: PLC0415
    from ser import prosody  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.confidence import Confidence  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.emotion import EmotionHead, LabelSmoother  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.nonspeech import NonSpeech  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.signal import HOP  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.stream import StreamProcessor  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.runtime.engine import OnnxEngine  # type: ignore[import-not-found]  # noqa: PLC0415

    engine = OnnxEngine(
        model_dir / "models" / "model_emb_int8.onnx",
        model_dir / "models" / "silero_vad.onnx",
        threads=args.threads,
    )
    timings: dict[str, list[float]] = {"vad": [], "model": [], "prosody": []}

    def timed(name: str, fn):  # type: ignore[no-untyped-def]
        def wrapper(*a, **k):  # type: ignore[no-untyped-def]
            t0 = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                timings[name].append((time.perf_counter() - t0) * 1000)

        return wrapper

    engine.speech_segments = timed("vad", engine.speech_segments)
    engine._forward = timed("model", engine._forward)  # noqa: SLF001
    import ser.demo.stream as stream_module  # type: ignore[import-not-found]  # noqa: PLC0415

    stream_module.components = timed("prosody", prosody.components)
    head = EmotionHead()
    processor = StreamProcessor(
        engine,
        "detector",
        None,
        interjection=False,
        labels=(head, LabelSmoother(head.classes, 0.5, 2)),
        confidence=Confidence(),
        nonspeech=NonSpeech(),
    )
    chunks = []
    for path in sorted((model_dir / "ser" / "demo" / "samples").glob("*.wav")):
        with wave.open(str(path)) as handle:
            chunks.append(np.frombuffer(handle.readframes(handle.getnframes()), "<i2"))
    audio = np.concatenate(chunks).astype(np.float32) / 32768
    totals: list[float] = []
    pos = 0
    for _ in range(args.steps):
        if pos + HOP > len(audio):
            pos = 0
        t0 = time.perf_counter()
        processor.push(audio[pos : pos + HOP])
        totals.append((time.perf_counter() - t0) * 1000)
        pos += HOP
    print(f"threads={args.threads} steps={len(totals)} (first 3 excluded)")
    for name, values in {"total": totals, **timings}.items():
        v = values[3:] if name == "total" else values[3:]
        if v:
            print(
                f"  {name:8s} p50={statistics.median(v):6.1f} p95={pct(v, 0.95):6.1f} "
                f"max={max(v):6.1f} ms (n={len(v)})"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
