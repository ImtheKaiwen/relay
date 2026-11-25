"""Separate-process worker for the SER v5 runtime (numpy + onnxruntime).

Started by ``SerV5Adapter`` as ``python -I -B -m <this module> <dir>`` with a sanitized
environment (no API keys). The model folder's Python code is imported only after the parent
verified every file against the reviewed SHA-256 list. A crash here never touches the voice
session: the parent just sees EOF and reports emotion as unavailable.

Wire format (stdin, binary, little endian)::

    header  <4s I I I> = b"RQ01", request_id, n_samples, flags  (bit0: audio not contiguous)
    payload n_samples * int16 PCM @ 16 kHz mono

Replies are JSON lines on stdout; the first is ``{"type":"ready",...}`` or ``{"type":"fatal",...}``.
Audio is never written to disk and never logged.
"""

from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path
from typing import Any

HEADER = struct.Struct("<4sIII")
MAGIC = b"RQ01"
FLAG_GAP = 1
STRIDE_SHIFT = 8  # flags >> 8 = number of NEW samples since the previous window
SAMPLE_RATE = 16000
MAX_SAMPLES = SAMPLE_RATE * 10  # hard cap per request (model window is 3 s)


def _reply(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _read_exact(stream: Any, size: int) -> bytes | None:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _load(model_dir: Path, threads: int) -> tuple[Any, Any, list[str], int]:
    sys.path.insert(0, str(model_dir))
    import numpy as np  # noqa: PLC0415
    from ser.demo.confidence import Confidence  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.emotion import (  # type: ignore[import-not-found]  # noqa: PLC0415
        EmotionHead,
        LabelSmoother,
    )
    from ser.demo.nonspeech import NonSpeech  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.signal import HOP  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.demo.stream import StreamProcessor  # type: ignore[import-not-found]  # noqa: PLC0415
    from ser.runtime.engine import OnnxEngine  # type: ignore[import-not-found]  # noqa: PLC0415

    engine = OnnxEngine(
        model_dir / "models" / "model_emb_int8.onnx",
        model_dir / "models" / "silero_vad.onnx",
        threads=threads,
    )
    head = EmotionHead()
    processor = StreamProcessor(
        engine,
        "detector",
        None,  # single-user desktop: no in-car driver/passenger tracker
        interjection=False,
        labels=(head, LabelSmoother(head.classes, 0.5, 2)),
        confidence=Confidence(),
        nonspeech=NonSpeech(),
    )
    # Warm-up: one second of silence compiles kernels without producing a label.
    processor.push(np.zeros(HOP, np.float32))
    processor.reset()
    return processor, np, list(head.classes), int(HOP)


def _classify(result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("speech"):
        quality = "out_of_domain" if result.get("speech_source") == "rejected" else "silence"
        return {"label": None, "score": None, "quality": quality}
    probs = result.get("emotion_probs") or {}
    label = result.get("emotion")
    score = probs.get(label) if isinstance(label, str) else None
    return {
        "label": label if isinstance(label, str) else None,
        "score": float(score) if score is not None else None,
        "quality": "usable" if label else "low_signal",
    }


def main() -> int:
    if len(sys.argv) < 2:
        _reply({"type": "fatal", "code": "BAD_ARGS"})
        return 2
    model_dir = Path(sys.argv[1]).resolve()
    threads = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    started = time.perf_counter()
    try:
        processor, np, labels, hop = _load(model_dir, threads)
    except ImportError as error:
        _reply({"type": "fatal", "code": "RUNTIME_DEPS_MISSING", "detail": type(error).__name__})
        return 3
    except Exception as error:
        _reply({"type": "fatal", "code": "MODEL_LOAD_FAILED", "detail": type(error).__name__})
        return 3
    _reply(
        {
            "type": "ready",
            "labels": labels,
            "load_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    )
    stdin = sys.stdin.buffer
    first = True
    while True:
        header = _read_exact(stdin, HEADER.size)
        if header is None:
            return 0  # parent closed the pipe
        magic, request_id, n_samples, flags = HEADER.unpack(header)
        if magic != MAGIC or n_samples > MAX_SAMPLES:
            _reply({"id": request_id, "ok": False, "error": "BAD_REQUEST"})
            return 4
        payload = _read_exact(stdin, n_samples * 2)
        if payload is None:
            return 0
        began = time.perf_counter()
        try:
            wav = np.frombuffer(payload, dtype="<i2").astype(np.float32) / 32768.0
            refill = first or bool(flags & FLAG_GAP) or n_samples <= hop
            # Contiguous window: only the newest hop is new audio. Otherwise (first window or
            # windows were dropped) refill the 3 s buffer in a single step.
            stride = (flags >> STRIDE_SHIFT) or hop
            out = processor.push(wav if refill else wav[-stride:])
            if refill:
                processor.since = 0
            first = False
            window = out[0] if out else {}
            _reply(
                {
                    "id": request_id,
                    "ok": True,
                    **_classify(window),
                    "ms": round((time.perf_counter() - began) * 1000, 1),
                }
            )
        except Exception as error:
            _reply({"id": request_id, "ok": False, "error": type(error).__name__})


if __name__ == "__main__":
    sys.exit(main())
