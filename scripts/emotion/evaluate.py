"""Evaluate the local SER model on a LOCAL folder of recordings (never uploads, never persists audio).

    uv run --project services/relay-runtime python scripts/emotion/evaluate.py <wav_dir> \
        [--labels labels.csv] [--model-dir <ser_v5_runtime>] [--out <report_dir>]

* ``labels.csv`` (optional): header ``file,label[,speaker]``; labels must be model classes.
* Per file: id, duration, sample rate, expected label, model label, VAD/quality counts, inference time,
  error. Raw softmax scores are written ONLY to the local report CSV (``top_score_local``).
* Metrics (confusion matrix, macro-F1, accuracy) are computed only when labels exist and cover at least
  two classes; otherwise the summary says NOT_TESTED. Nothing is invented.
* Recordings and reports stay on this machine: ``tests/manual/emotion-tr/`` and ``.local/`` are ignored.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from relay_runtime.emotion.adapters.ser_v5 import (
    HOP_MS,
    LABELS,
    WINDOW_MS,
    SerV5Adapter,
)
from relay_runtime.emotion.contract import AudioWindow
from relay_runtime.emotion.evaluation import (
    WavError,
    accuracy,
    confusion_matrix,
    file_level_label,
    load_labels,
    macro_f1,
    read_wav_pcm16_mono_16k,
    write_rows_csv,
)

REPO = Path(__file__).resolve().parents[2]
WINDOW_BYTES = WINDOW_MS * 16 * 2
HOP_BYTES = HOP_MS * 16 * 2


async def evaluate_file(
    path: Path, model_dir: Path, expected: str | None
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "file": path.name,
        "duration_s": "",
        "sample_rate": "",
        "resampled": "",
        "expected": expected or "",
        "predicted": "",
        "windows": 0,
        "usable": 0,
        "silence": 0,
        "out_of_domain": 0,
        "latency_mean_ms": "",
        "latency_max_ms": "",
        "top_score_local": "",
        "error": "",
    }
    try:
        pcm, info = read_wav_pcm16_mono_16k(path)
    except WavError as error:
        row["error"] = str(error)
        return row
    row.update(
        duration_s=round(info.duration_s, 2),
        sample_rate=info.sample_rate,
        resampled=info.resampled,
    )
    adapter = SerV5Adapter(model_dir)
    try:
        await adapter.load()
        starts = list(range(0, max(len(pcm) - WINDOW_BYTES, 0) + 1, HOP_BYTES)) or [0]
        labels: list[str | None] = []
        latencies: list[float] = []
        scores: list[float] = []
        for index, offset in enumerate(starts):
            chunk = pcm[offset : offset + WINDOW_BYTES]
            if len(chunk) < 2:
                continue
            started = time.perf_counter()
            result = await adapter.infer(
                AudioWindow(
                    "eval", 1, index * HOP_MS, index * HOP_MS + WINDOW_MS, chunk
                )
            )
            latencies.append((time.perf_counter() - started) * 1000)
            labels.append(result.label)
            if result.quality == "silence":
                row["silence"] += 1
            elif result.quality == "out_of_domain":
                row["out_of_domain"] += 1
            if result.label:
                row["usable"] += 1
                if result.score is not None:
                    scores.append(result.score)
        row["windows"] = len(labels)
        row["predicted"] = file_level_label(labels) or ""
        if latencies:
            row["latency_mean_ms"] = round(statistics.mean(latencies), 1)
            row["latency_max_ms"] = round(max(latencies), 1)
        if scores:
            row["top_score_local"] = round(max(scores), 3)
    except Exception as error:  # noqa: BLE001 - one bad file must not stop the run
        row["error"] = type(error).__name__
    finally:
        await adapter.close()
    return row


def summarize(rows: list[dict[str, Any]], labels_map: dict[str, str]) -> dict[str, Any]:
    ok = [r for r in rows if not r["error"]]
    summary: dict[str, Any] = {
        "files": len(rows),
        "files_ok": len(ok),
        "files_error": len(rows) - len(ok),
        "files_no_speech_label": sum(1 for r in ok if not r["predicted"]),
        "labelled_files": 0,
        "metrics": "NOT_TESTED",
        "note": "Turkish accuracy is unknown unless labelled Turkish recordings are evaluated.",
    }
    labelled = [r for r in ok if r["expected"]]
    summary["labelled_files"] = len(labelled)
    bad = sorted({r["expected"] for r in labelled} - set(LABELS))
    if bad:
        summary["metrics"] = "NOT_TESTED"
        summary["note"] = (
            f"labels outside the model classes were ignored for metrics: {bad}"
        )
        labelled = [r for r in labelled if r["expected"] in LABELS]
    classes_present = {r["expected"] for r in labelled}
    if len(labelled) >= 2 and len(classes_present) >= 2:
        expected = [r["expected"] for r in labelled]
        predicted = [r["predicted"] or "unknown" for r in labelled]
        summary["metrics"] = {
            "n": len(labelled),
            "accuracy": round(accuracy(expected, predicted) or 0.0, 4),
            "macro_f1": round(macro_f1(expected, predicted, list(LABELS)) or 0.0, 4),
            "confusion_matrix": confusion_matrix(expected, predicted, list(LABELS)),
            "caveat": "small, possibly single-speaker sets are not a benchmark",
        }
    elif labelled and not bad:
        summary["note"] = (
            "labelled files cover fewer than two classes: no metrics computed"
        )
    return summary


async def main_async(args: argparse.Namespace) -> int:
    wav_dir = Path(args.wav_dir)
    files = sorted(wav_dir.glob("*.wav"))
    model_dir = Path(args.model_dir or os.environ.get("RELAY_EMOTION_MODEL_DIR", ""))
    if not files:
        print(f"no .wav files in {wav_dir}: nothing evaluated (NOT_TESTED)")
        return 0
    if not model_dir.is_dir():
        print(
            "model folder not found (set --model-dir or RELAY_EMOTION_MODEL_DIR)",
            file=sys.stderr,
        )
        return 2
    labels_map = load_labels(Path(args.labels)) if args.labels else {}
    rows = [await evaluate_file(f, model_dir, labels_map.get(f.name)) for f in files]
    summary = summarize(rows, labels_map)
    out_dir = Path(args.out) if args.out else REPO / ".local" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out_dir / f"emotion-eval-{stamp}.csv").write_text(
        write_rows_csv(rows), encoding="utf-8"
    )
    (out_dir / f"emotion-eval-{stamp}.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8"
    )
    print(json.dumps(summary, indent=1))
    print(f"report: {out_dir / f'emotion-eval-{stamp}.csv'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("wav_dir")
    parser.add_argument("--labels")
    parser.add_argument("--model-dir")
    parser.add_argument("--out")
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
