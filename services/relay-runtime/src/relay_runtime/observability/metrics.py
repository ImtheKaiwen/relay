"""Minimal monotonic markers + bounded latency windows (07 §4).

No numbers are fabricated: a metric without samples reports ``available=False``.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Final

DEFAULT_WINDOW: Final[int] = 256


@dataclass(frozen=True, slots=True)
class LatencySummary:
    name: str
    available: bool
    count: int
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None


def _percentile(sorted_values: list[float], fraction: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = fraction * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


@dataclass(slots=True)
class LatencyWindow:
    name: str
    capacity: int = DEFAULT_WINDOW
    _samples: deque[float] = field(init=False)
    count: int = 0

    def __post_init__(self) -> None:
        self._samples = deque(maxlen=self.capacity)

    def record(self, duration_ms: float) -> None:
        self._samples.append(duration_ms)
        self.count += 1

    def summary(self) -> LatencySummary:
        if not self._samples:
            return LatencySummary(self.name, False, 0, None, None, None)
        values = sorted(self._samples)
        return LatencySummary(
            name=self.name,
            available=True,
            count=self.count,
            p50_ms=round(_percentile(values, 0.50), 3),
            p95_ms=round(_percentile(values, 0.95), 3),
            max_ms=round(values[-1], 3),
        )


class Stopwatch:
    """``with Stopwatch(window): ...`` records the elapsed monotonic milliseconds."""

    def __init__(self, window: LatencyWindow) -> None:
        self._window = window
        self._start = 0.0

    def __enter__(self) -> Stopwatch:
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._window.record((time.perf_counter() - self._start) * 1000.0)


@dataclass(slots=True)
class RuntimeMetrics:
    """Process-local counters/latencies surfaced through control-channel health."""

    tool_round_trip: LatencyWindow = field(default_factory=lambda: LatencyWindow("tool_round_trip"))
    approval_wait: LatencyWindow = field(default_factory=lambda: LatencyWindow("approval_wait"))
    emotion_inference: LatencyWindow = field(
        default_factory=lambda: LatencyWindow("emotion_inference")
    )
    interruption: LatencyWindow = field(default_factory=lambda: LatencyWindow("interruption"))
    # runtime -> UI -> runtime for one vehicle request
    vehicle_round_trip: LatencyWindow = field(
        default_factory=lambda: LatencyWindow("vehicle_round_trip")
    )
    inbound_audio_dropped: int = 0
    outbound_audio_dropped: int = 0
    outbound_emotion_context: int = 0

    def snapshot(self) -> dict[str, object]:
        def as_dict(summary: LatencySummary) -> dict[str, object]:
            return {
                "available": summary.available,
                "count": summary.count,
                "p50_ms": summary.p50_ms,
                "p95_ms": summary.p95_ms,
                "max_ms": summary.max_ms,
            }

        return {
            "tool_round_trip": as_dict(self.tool_round_trip.summary()),
            "approval_wait": as_dict(self.approval_wait.summary()),
            "emotion_inference": as_dict(self.emotion_inference.summary()),
            "interruption": as_dict(self.interruption.summary()),
            "vehicle_round_trip": as_dict(self.vehicle_round_trip.summary()),
            "inbound_audio_dropped": self.inbound_audio_dropped,
            "outbound_audio_dropped": self.outbound_audio_dropped,
            "outbound_emotion_context": self.outbound_emotion_context,
        }
