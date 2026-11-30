"""EmotionEngine: consent-gated, bounded, fail-safe local inference (09, ADR-008).

Guarantees enforced here and covered by tests:

* ``off`` (default): no adapter is loaded, ``submit`` drops immediately, nothing
  is inferred and no ``emotion.observation`` is ever produced.
* At most ``queue_size`` windows wait (drop-oldest). ``submit`` never awaits, so
  the voice event loop is never blocked by emotion work.
* Mode changes bump an *epoch*; queued windows and in-flight results of an older
  epoch are discarded (consent-revocation race, EM-T07).
* Adapter load/infer errors or timeouts degrade only emotion; voice is untouched.
* ``adaptive`` needs both consents. The engine itself sends nothing anywhere: what may
  reach a provider is decided per session by ``emotion.tone.ToneConditioner``.
* Observations are bound to the current session/turn; stale ones are dropped.
"""

from __future__ import annotations

import array
import asyncio
import contextlib
import logging
import math
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.emotion.contract import (
    AudioWindow,
    EmotionMode,
    EmotionObservation,
    EmotionSource,
    ManifestInput,
    ModelManifest,
    ModelState,
    RawInference,
)
from relay_runtime.emotion.inference import EmotionModelAdapter
from relay_runtime.observability.metrics import RuntimeMetrics

logger = logging.getLogger(__name__)

# v2: the sharing consent became real (fixed speaking-style notes to OpenAI).
CONSENT_VERSION: Final[str] = "emotion-consent-v2"
POLICY_DISABLED: Final[str] = "DISABLED_BY_POLICY"
_ACCEPTING: Final[frozenset[ModelState]] = frozenset({ModelState.READY, ModelState.DEGRADED})


@dataclass(frozen=True, slots=True)
class EmotionEvent:
    kind: Literal["emotion.status", "emotion.observation"]
    session_id: str | None
    turn_id: int | None
    payload: dict[str, Any]
    # In-process only (never serialised): what the tone conditioner reads.
    observation: EmotionObservation | None = field(default=None, compare=False)


def normalize(
    manifest: ModelManifest,
    window: AudioWindow,
    raw: RawInference,
    *,
    source: EmotionSource,
    latency_ms: float,
    model_status: str,
) -> EmotionObservation | None:
    """Raw adapter output -> the one result contract used by the desktop and web builds."""
    label, score, quality = raw.label, raw.score, str(raw.quality)
    if label is not None and label not in manifest.output.labels:
        label = None  # never surface a label the model card does not define
    if quality not in {"usable", "low_signal", "silence", "out_of_domain", "error"}:
        quality = "error"
    try:
        if score is not None and score < manifest.output.uncertain_threshold:
            label = None
        if quality != "usable":
            label = None
        calibrated = manifest.output.score_semantics == "calibrated_probability"
        return EmotionObservation(
            session_id=window.session_id,
            turn_id=window.turn_id,
            label=label,
            score=score,
            confidence_kind="calibrated_probability" if calibrated else "uncalibrated_model_score",
            quality=quality,  # type: ignore[arg-type]
            model_id=manifest.model_id,
            model_version=manifest.version,
            source=source,
            start_mono_ms=window.start_mono_ms,
            end_mono_ms=window.end_mono_ms,
            latency_ms=latency_ms,
            energy=loudness(window.pcm_mono),
            observed_at_ms=int(time.time() * 1000),
            model_status=model_status,
        )
    except ValueError:
        return None  # NaN/inf/out-of-range scores are rejected


def loudness(pcm: bytes) -> float:
    """RMS level of 16-bit audio on a -60..0 dBFS scale mapped to 0..1."""
    samples = array.array("h", pcm[: len(pcm) // 2 * 2])[::4]  # every 4th is enough
    if not samples:
        return 0.0
    rms = math.sqrt(sum(x * x for x in samples) / len(samples)) / 32768.0
    if rms <= 0.0:
        return 0.0
    return min(1.0, max(0.0, (20.0 * math.log10(rms) + 60.0) / 60.0))


EmotionPublisher = Callable[[EmotionEvent], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ModeRequest:
    mode: EmotionMode
    consent_version: str
    local_analysis_consent: bool
    share_with_provider_consent: bool


@dataclass(frozen=True, slots=True)
class ModeResult:
    ok: bool
    mode: EmotionMode
    error: ErrorCode | None = None
    reason: str | None = None


class EmotionEngine:
    def __init__(
        self,
        adapter_factory: Callable[[], EmotionModelAdapter],
        publish: EmotionPublisher,
        *,
        metrics: RuntimeMetrics | None = None,
        source: EmotionSource = "local_emotion_model",
        queue_size: int = 2,
        inference_timeout_s: float = 1.0,
        load_timeout_s: float = 10.0,
        max_consecutive_failures: int = 3,
        ui_min_interval_s: float = 0.25,
        recovery_delays_s: tuple[float, ...] = (5.0, 15.0, 45.0),
        allowed: bool = True,
    ) -> None:
        if queue_size < 1:
            raise ValueError("queue_size must be >= 1")
        self._adapter_factory = adapter_factory
        self._publish = publish
        self._metrics = metrics or RuntimeMetrics()
        self._source: EmotionSource = source
        # Deployment policy, above any user consent: inferring emotions is not permitted in
        # workplace or education use (09 §8), so shipped builds start with it switched off.
        self._allowed = allowed
        self._queue: deque[tuple[int, AudioWindow]] = deque(maxlen=queue_size)
        self._wakeup = asyncio.Event()
        self._timeout = inference_timeout_s
        self._load_timeout = load_timeout_s
        self._max_failures = max_consecutive_failures
        self._ui_interval = ui_min_interval_s
        self._recovery_delays = recovery_delays_s
        self._recovery: asyncio.Task[None] | None = None
        self.recoveries = 0
        self._mode = EmotionMode.OFF
        self._state = ModelState.OFF
        self._reason: str | None = None
        self._epoch = 0
        self._adapter: EmotionModelAdapter | None = None
        self._worker: asyncio.Task[None] | None = None
        self._failures = 0
        self._last_publish = 0.0
        self._session_id: str | None = None
        self._turn_id: int | None = None
        # Counters (exposed for tests/health; never persisted)
        self.windows_submitted = 0
        self.windows_dropped_off = 0
        self.windows_dropped_overflow = 0
        self.windows_dropped_stale = 0
        self.inferences_started = 0
        self.observations_published = 0

    # ----------------------------------------------------------------- state
    @property
    def mode(self) -> EmotionMode:
        return self._mode

    @property
    def model_state(self) -> ModelState:
        return self._state

    @property
    def input_spec(self) -> ManifestInput | None:
        """Input contract of the *loaded* model (None unless READY)."""
        if self._state not in _ACCEPTING or self._adapter is None:
            return None
        manifest = self._adapter.manifest
        return manifest.input if manifest is not None else None

    @property
    def queue_depth(self) -> int:
        return len(self._queue)

    def status_payload(self) -> dict[str, Any]:
        manifest = self._adapter.manifest if self._adapter is not None else None
        return {
            "mode": self._mode.value,
            "model_state": self._state.value,
            "reason": self._reason,
            "source": self._source if self._mode is not EmotionMode.OFF else None,
            "model_id": manifest.model_id if manifest else None,
            "model_version": manifest.version if manifest else None,
            "adaptive_available": self._allowed,
            "adaptive_blocked_reason": None if self._allowed else POLICY_DISABLED,
            "queue_capacity": self._queue.maxlen,
        }

    def bind_session(self, session_id: str | None, turn_id: int | None) -> None:
        if session_id != self._session_id or (turn_id or 0) < (self._turn_id or 0):
            self._drop_queue()
        self._session_id = session_id
        self._turn_id = turn_id

    # ----------------------------------------------------------------- consent/mode
    async def set_mode(self, request: ModeRequest) -> ModeResult:
        if request.mode is EmotionMode.OFF:
            await self._stop(reason=None)
            return ModeResult(True, self._mode)
        if not self._allowed:
            return ModeResult(False, self._mode, ErrorCode.EMOTION_MODE_BLOCKED, POLICY_DISABLED)
        consented = request.consent_version == CONSENT_VERSION and request.local_analysis_consent
        if request.mode is EmotionMode.ADAPTIVE:
            consented = consented and request.share_with_provider_consent
        if not consented:
            return ModeResult(False, self._mode, ErrorCode.EMOTION_CONSENT_REQUIRED)
        failed = self._state in {ModelState.UNAVAILABLE, ModelState.ERROR}
        if self._mode is EmotionMode.OFF or failed:
            if failed:
                await self._stop(reason=None)  # "retry": release what is left, load again
            self._mode = request.mode
            self._epoch += 1
            self._drop_queue()
            await self._start()
        elif self._mode is not request.mode:
            # Local analysis goes on: only whether notes may leave the device changed.
            self._mode = request.mode
            await self._emit_status()
        return ModeResult(True, self._mode)

    async def _start(self) -> None:
        epoch = self._epoch
        self._set_state(ModelState.LOADING, None)
        await self._emit_status()
        adapter: EmotionModelAdapter | None = None
        try:
            adapter = self._adapter_factory()  # construction can fail too (missing data file)
            await asyncio.wait_for(adapter.load(), self._load_timeout)
        except Exception as error:
            reason = str(error) if str(error).isupper() else "MODEL_LOAD_FAILED"
            logger.info("emotion model unavailable: %s", reason)
            if adapter is not None:
                with contextlib.suppress(Exception):
                    await adapter.close()
            if epoch == self._epoch:
                self._set_state(ModelState.UNAVAILABLE, reason)
                await self._emit_status()
            return
        if epoch != self._epoch or self._mode is EmotionMode.OFF:
            await adapter.close()
            return
        self._adapter = adapter
        self._failures = 0
        self._set_state(ModelState.READY, None)
        self._worker = asyncio.create_task(self._run(epoch), name="relay-emotion-worker")
        await self._emit_status()

    async def _stop(self, *, reason: str | None) -> None:
        self._mode = EmotionMode.OFF
        self._epoch += 1
        self._drop_queue()
        recovery, self._recovery = self._recovery, None
        if recovery is not None:
            recovery.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await recovery
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await worker
        adapter, self._adapter = self._adapter, None
        if adapter is not None:
            with contextlib.suppress(Exception):
                await adapter.close()
        self._set_state(ModelState.OFF, reason)
        await self._emit_status()

    async def close(self) -> None:
        await self._stop(reason="shutdown")

    # ----------------------------------------------------------------- data path
    def submit(self, window: AudioWindow) -> bool:
        """Non-blocking enqueue. Returns False when the window is not accepted."""
        if self._mode is EmotionMode.OFF or self._state not in _ACCEPTING:
            self.windows_dropped_off += 1
            return False
        if window.session_id != self._session_id or window.turn_id != self._turn_id:
            self.windows_dropped_stale += 1
            return False
        if len(self._queue) == self._queue.maxlen:
            self.windows_dropped_overflow += 1  # deque(maxlen) drops the oldest
        self._queue.append((self._epoch, window))
        self.windows_submitted += 1
        self._wakeup.set()
        return True

    def _drop_queue(self) -> None:
        self._queue.clear()
        self._wakeup.clear()

    async def _run(self, epoch: int) -> None:
        adapter = self._adapter
        assert adapter is not None
        while epoch == self._epoch:
            if not self._queue:
                self._wakeup.clear()
                await self._wakeup.wait()
                continue
            window_epoch, window = self._queue.popleft()
            if window_epoch != self._epoch:
                continue
            self.inferences_started += 1
            started = time.perf_counter()
            try:
                raw = await asyncio.wait_for(adapter.infer(window), self._timeout)
            except Exception:
                await self._on_failure(epoch)
                if self._state is ModelState.ERROR:
                    return
                continue
            latency_ms = (time.perf_counter() - started) * 1000.0
            self._metrics.emotion_inference.record(latency_ms)
            if epoch != self._epoch or self._mode is EmotionMode.OFF:
                return  # consent revoked during inference: discard result
            observation = self._normalize(window, raw.label, raw.score, raw.quality, latency_ms)
            if observation is None:
                continue
            if self._failures:
                self._failures = 0
                self._set_state(ModelState.READY, None)
                await self._emit_status()
            await self._maybe_publish(observation)

    async def _on_failure(self, epoch: int) -> None:
        if epoch != self._epoch:
            return
        self._failures += 1
        state = ModelState.ERROR if self._failures >= self._max_failures else ModelState.DEGRADED
        self._set_state(state, "INFERENCE_FAILED")
        await self._emit_status()
        if state is ModelState.ERROR and self._recovery_delays and self._recovery is None:
            self._recovery = asyncio.create_task(
                self._recover(epoch), name="relay-emotion-recovery"
            )

    def _superseded(self, epoch: int) -> bool:
        return epoch != self._epoch or self._mode is EmotionMode.OFF

    async def _recover(self, epoch: int) -> None:
        """Bounded self-healing after ERROR: rebuild the adapter with growing back-off.

        Voice is never involved. A user switching the mode (epoch change) cancels recovery; after
        the last attempt the engine stays in ERROR until the mode is toggled again.
        """
        try:
            for delay in self._recovery_delays:
                await asyncio.sleep(delay)
                if self._superseded(epoch):
                    return
                old, self._adapter = self._adapter, None
                if old is not None:
                    with contextlib.suppress(Exception):
                        await old.close()
                adapter = None
                try:
                    adapter = self._adapter_factory()
                    await asyncio.wait_for(adapter.load(), self._load_timeout)
                except Exception:
                    if adapter is not None:
                        with contextlib.suppress(Exception):
                            await adapter.close()
                    logger.info("emotion recovery attempt failed")
                    continue
                if self._superseded(epoch):
                    await adapter.close()
                    return
                self._adapter = adapter
                self._failures = 0
                self.recoveries += 1
                self._set_state(ModelState.READY, None)
                self._worker = asyncio.create_task(self._run(epoch), name="relay-emotion-worker")
                self._recovery = None
                await self._emit_status()
                return
        finally:
            if epoch == self._epoch and self._state is not ModelState.READY:
                self._recovery = None  # exhausted: stays in ERROR until the mode is toggled

    def _normalize(
        self,
        window: AudioWindow,
        label: str | None,
        score: float | None,
        quality: str,
        latency_ms: float,
    ) -> EmotionObservation | None:
        adapter = self._adapter
        manifest = adapter.manifest if adapter is not None else None
        if manifest is None:
            return None
        if window.session_id != self._session_id or window.turn_id != self._turn_id:
            self.windows_dropped_stale += 1
            return None
        return normalize(
            manifest,
            window,
            RawInference(label, score, quality),  # type: ignore[arg-type]
            source=self._source,
            latency_ms=latency_ms,
            model_status=self._state.value,
        )

    async def _maybe_publish(self, observation: EmotionObservation) -> None:
        now = time.monotonic()
        if now - self._last_publish < self._ui_interval:
            return  # UI is capped at ~4 Hz (E-UI)
        self._last_publish = now
        self.observations_published += 1
        await self._publish(
            EmotionEvent(
                "emotion.observation",
                observation.session_id,
                observation.turn_id,
                observation.public(),
                observation,
            )
        )

    def _set_state(self, state: ModelState, reason: str | None) -> None:
        self._state = state
        self._reason = reason

    async def _emit_status(self) -> None:
        await self._publish(
            EmotionEvent("emotion.status", self._session_id, self._turn_id, self.status_payload())
        )


class PcmWindower:
    """Turns 16 kHz PCM16 capture frames into manifest-sized windows (bounded)."""

    def __init__(self, *, sample_rate_hz: int, window_ms: int, hop_ms: int) -> None:
        self._bytes_per_ms = sample_rate_hz * 2 // 1000
        self._window = window_ms * self._bytes_per_ms
        self._hop = max(hop_ms, 1) * self._bytes_per_ms
        self._buffer = bytearray()
        self._buffer_start_ms = 0

    def push(
        self, pcm: bytes, *, timestamp_ms: int, session_id: str, turn_id: int
    ) -> AudioWindow | None:
        if not self._buffer:
            self._buffer_start_ms = timestamp_ms
        self._buffer.extend(pcm)
        if len(self._buffer) > self._window * 2:
            # Hard bound: never keep more than two windows of audio in memory.
            excess = len(self._buffer) - self._window
            del self._buffer[:excess]
            self._buffer_start_ms += excess // self._bytes_per_ms
        if len(self._buffer) < self._window:
            return None
        start = self._buffer_start_ms
        window = AudioWindow(
            session_id=session_id,
            turn_id=turn_id,
            start_mono_ms=start,
            end_mono_ms=start + self._window // self._bytes_per_ms,
            pcm_mono=bytes(self._buffer[: self._window]),
        )
        del self._buffer[: self._hop]
        self._buffer_start_ms += self._hop // self._bytes_per_ms
        return window

    def clear(self) -> None:
        self._buffer.clear()
