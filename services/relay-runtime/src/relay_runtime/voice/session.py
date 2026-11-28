"""LiveSession: one voice session = Gateway media bridge + Agent tool bridge.

Flow (PRD success definition, fake provider in WP-01)::

    UI audio --binary WS--> DesktopMediaPort --Gateway VoiceBridgeSession--> provider.media
    provider.events(): ToolCallProposed --> RelayToolRuntime (kaiwen-agent policy,
        approval, idempotency) --> provider.submit_tool_result (same session)
    provider.media audio --Gateway bridge--> DesktopMediaPort --binary WS--> UI

The semantic channel never blocks media: tool calls run in bounded side tasks.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, Final

from kaiwen_gateway.modules.voice import VoiceBridgeSession, VoiceBridgeState

from relay_runtime.agent.tool_runtime import RelayToolRuntime, ToolCallRequest
from relay_runtime.approvals.gate import InteractiveApprovalGate
from relay_runtime.contracts.audio_frame import SAMPLE_RATE_HZ, WireAudioFrame
from relay_runtime.contracts.envelope import ErrorCode, EventType
from relay_runtime.emotion.contract import EmotionMode, EmotionObservation
from relay_runtime.emotion.engine import EmotionEngine, PcmWindower
from relay_runtime.emotion.tone import Tone, ToneConditioner
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.providers.base import (
    ProviderFailure,
    RealtimeProvider,
    ResponseDone,
    ToolCallCancelled,
    ToolCallProposed,
    TranscriptDelta,
    TranscriptFinal,
)
from relay_runtime.providers.wire_trace import SIGNAL_PEAK, ProviderTrace, classify, peak_of
from relay_runtime.tools.tasks import summarize_call
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice.desktop_port import DesktopMediaPort

logger = logging.getLogger(__name__)

MAX_CONCURRENT_TOOL_CALLS: Final[int] = 4
# A paid provider must confirm the session within this time.
PROVIDER_READY_TIMEOUT_S: Final[float] = 12.0
# Shorter sessions are not diagnosed: there was no time for anything to happen.
MIN_DIAGNOSED_S: Final[float] = 5.0
# A provider that needs a continuous stream gets silence when no microphone frame has arrived
# for this long, in 20 ms frames at real-time pace.
MIC_GAP_S: Final[float] = 0.2
SILENT_FRAME: Final[bytes] = bytes(640)
# After "interrupt" no silence is sent for this long: the next input would end the adapter's
# suppression of the answer the user has just cut off.
SILENCE_HOLD_AFTER_INTERRUPT_S: Final[float] = 2.0
# GPT-Live sends no "answer finished" event for what it says itself: after this long without
# new assistant words the session is listening again.
SPOKEN_QUIET_S: Final[float] = 1.5
# A speaking-style note is not sent while the assistant produced words this recently: GPT-Live
# documents that appended instructions can interrupt speech in progress.
GUIDANCE_QUIET_S: Final[float] = 2.0
GUIDANCE_TICK_S: Final[float] = 1.0

Emit = Callable[[EventType, dict[str, Any], int | None], Awaitable[None]]


class LiveSession:
    def __init__(
        self,
        *,
        session_id: str,
        provider: RealtimeProvider,
        tool_runtime: RelayToolRuntime,
        approval_gate: InteractiveApprovalGate,
        emotion: EmotionEngine,
        emit: Emit,
        send_audio: Callable[[WireAudioFrame], None],
        clear_audio: Callable[[], int],
        metrics: RuntimeMetrics,
        max_duration_s: int | None = None,
        on_stopped: Callable[[], None] | None = None,
        vehicle: VehicleBridge | None = None,
    ) -> None:
        self.session_id = session_id
        self._provider = provider
        self._tools = tool_runtime
        self._gate = approval_gate
        self._emotion = emotion
        self._emit = emit
        self._metrics = metrics
        self._port = DesktopMediaPort(send_to_ui=send_audio, clear_ui_output=clear_audio)
        self._bridge = VoiceBridgeSession(
            call_id=session_id,
            tenant_id="relay-local",
            telephony_port=self._port,
            ai_port=provider.media,
            queue_capacity=8,
            backpressure_timeout=0.5,
        )
        self._events_task: asyncio.Task[None] | None = None
        self._monitor_task: asyncio.Task[None] | None = None
        self._tool_tasks: set[asyncio.Task[None]] = set()
        self._active = False
        self._windower: PcmWindower | None = None
        self._max_duration_s = max_duration_s
        self._limit_task: asyncio.Task[None] | None = None
        self._on_stopped = on_stopped
        self._vehicle = vehicle
        self._withdrawn_calls: set[str] = set()
        self._budget_reached = False  # no further backend response may be requested
        self._budget_stop: asyncio.Task[None] | None = None
        trace = getattr(provider, "trace", None)
        self._trace: ProviderTrace | None = trace if isinstance(trace, ProviderTrace) else None
        self._ready = asyncio.Event()
        self._ready_task: asyncio.Task[None] | None = None
        self._state_tasks: set[asyncio.Task[None]] = set()
        self._started_at = 0.0
        self._error_sent = False
        self._mic_frames = 0
        self._mic_signal_frames = 0
        self._mic_peak = 0
        self._user_transcripts = 0
        self._assistant_transcripts = 0
        self._tool_calls_seen = 0
        self._continuous = bool(getattr(provider, "continuous_audio", False))
        self._keepalive_task: asyncio.Task[None] | None = None
        self._last_mic_at: float | None = None
        self._hold_silence_until = 0.0
        self._silence_frames = 0
        self._marks: dict[str, int] = {}
        self._quiet_task: asyncio.Task[None] | None = None
        self._assistant_at: float | None = None
        self._tone_task: asyncio.Task[None] | None = None
        self._conditioner: ToneConditioner | None = None
        if getattr(provider, "supports_guidance", False):
            self._conditioner = ToneConditioner(
                provider.set_guidance,  # type: ignore[attr-defined]
                allowed=lambda: self._active
                and self._ready.is_set()
                and emotion.mode is EmotionMode.ADAPTIVE,
                assistant_quiet=self._assistant_quiet,
                notify=self._guidance_changed,
            )

    # ------------------------------------------------------------------ properties
    @property
    def turn_id(self) -> int:
        return self._bridge.current_turn_id

    @property
    def active(self) -> bool:
        return self._active

    @property
    def port(self) -> DesktopMediaPort:
        return self._port

    @property
    def bridge(self) -> VoiceBridgeSession:
        return self._bridge

    def provider_summary(self) -> dict[str, Any]:
        """Content-free counters of the provider side, for diagnostics."""
        codes = getattr(self._provider, "error_codes", [])
        return {
            "backend_responses": int(getattr(self._provider, "backend_responses", 0)),
            "provider_error_codes": ",".join(codes),
        }

    def capabilities(self) -> dict[str, Any]:
        caps = self._provider.descriptor.public()["capabilities"]
        # A provider can lose tool support mid-session (backend settings rejected).
        tools = bool(caps["tool_calling"]) and bool(
            getattr(self._provider, "tools_available", True)
        )
        delegated = "delegated_tools" in self._provider.descriptor.notes
        return {
            **caps,
            "tool_calling": tools,
            "tool_mode": ("responses_delegation" if delegated else "native") if tools else "none",
            "provider_id": self._provider.descriptor.provider_id,
            "verification": self._provider.descriptor.verification,
            "audio": {"format": "pcm16le", "sample_rate_hz": SAMPLE_RATE_HZ, "frame_ms": 20},
            "tools": list(self._tools.tool_names) if tools else [],
        }

    async def _state(self, state: str, reason: str | None = None) -> None:
        payload: dict[str, Any] = {"state": state, "reason": reason}
        if state in {"ready", "listening"}:
            payload["capabilities"] = self.capabilities()
        await self._emit("session.state", payload, self.turn_id)

    # ------------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        await self._state("connecting")
        if self._trace is not None:
            self._trace.listener = self._milestone
        await self._bridge.start()
        self._active = True
        self._started_at = time.monotonic()
        self._emotion.bind_session(self.session_id, self.turn_id)
        self._events_task = asyncio.create_task(
            self._consume_events(), name="relay-provider-events"
        )
        self._monitor_task = asyncio.create_task(
            self._monitor_bridge(), name="relay-bridge-monitor"
        )
        if self._max_duration_s is not None:
            self._limit_task = asyncio.create_task(
                self._enforce_duration_limit(self._max_duration_s), name="relay-live-limit"
            )
        if self._trace is None:
            await self._state("ready")
            await self._state("listening")
        else:
            # "Ready" only once the provider has confirmed the session.
            self._ready_task = asyncio.create_task(self._await_ready(), name="relay-live-ready")

    async def _await_ready(self) -> None:
        try:
            await asyncio.wait_for(self._ready.wait(), PROVIDER_READY_TIMEOUT_S)
        except TimeoutError:
            if self._active:
                await self._fail(self._failure_code("PROVIDER_TIMEOUT"), "provider_not_ready")
            return
        if self._active:
            if self._continuous:
                self._keepalive_task = asyncio.create_task(
                    self._keep_audio_flowing(), name="relay-live-silence"
                )
            if self._conditioner is not None:
                self._tone_task = asyncio.create_task(self._tick_tone(), name="relay-live-tone")
            await self._state("ready")
            await self._state("listening")

    # ------------------------------------------------------------------ speaking style
    async def on_emotion(self, observation: EmotionObservation) -> None:
        """Called by the composition for this session's own estimates."""
        if self._conditioner is not None and observation.session_id == self.session_id:
            await self._conditioner.observe(observation)

    async def refresh_guidance(self) -> None:
        """Consent changed: withdraw a note that may no longer stand."""
        if self._conditioner is not None:
            await self._conditioner.tick()

    async def _tick_tone(self) -> None:
        """Estimates expire even when no new one arrives (microphone closed, silence)."""
        while self._active:
            await asyncio.sleep(GUIDANCE_TICK_S)
            await self.refresh_guidance()

    def _assistant_quiet(self) -> bool:
        spoke = self._assistant_at
        return spoke is None or time.monotonic() - spoke >= GUIDANCE_QUIET_S

    async def _guidance_changed(self, state: str, tone: Tone) -> None:
        if state == "applied":
            self._metrics.outbound_emotion_context += 1
        await self._emit("emotion.guidance", {"state": state, "tone": tone}, self.turn_id)

    async def _keep_audio_flowing(self) -> None:
        """Send silence while the microphone is closed or has not started yet.

        Without it a sentence followed by closing the microphone leaves GPT-Live waiting for
        audio that never comes, and it neither transcribes nor answers.
        """
        period = 0.02
        sent_until = time.monotonic()
        sequence = 0
        while self._active:
            await asyncio.sleep(period)
            now = time.monotonic()
            speaking = self._last_mic_at is not None and now - self._last_mic_at < MIC_GAP_S
            if speaking or now < self._hold_silence_until:
                sent_until = now
                continue
            due = min(10, int((now - sent_until) / period))  # catch up with coarse timers
            for _ in range(due):
                sequence += 1
                frame = WireAudioFrame(sequence, 0, self._since_start_ms(), SILENT_FRAME)
                if self._port.push_inbound(frame):
                    self._silence_frames += 1
            sent_until += due * period

    def _since_start_ms(self) -> int:
        return int((time.monotonic() - self._started_at) * 1000)

    def _milestone(self, name: str) -> None:
        """Called by the wire trace, inside the adapter's task: only schedule."""
        if name == "ready":
            self._ready.set()
            return
        update = {"speech": ("listening", "speech_detected"), "response": ("thinking", None)}.get(
            name
        )
        if update and self._active and self._ready.is_set():
            task = asyncio.create_task(self._state(*update))
            self._state_tasks.add(task)
            task.add_done_callback(self._state_tasks.discard)

    def _failure_code(self, fallback: str) -> str:
        if self._trace is not None and self._trace.failure:
            return self._trace.failure
        error = self._bridge.error
        if error is not None:
            chain = [error, error.__cause__, error.__context__]
            code = classify(" ".join(f"{type(e).__name__} {e}" for e in chain if e is not None))
            if code != "PROVIDER_UNAVAILABLE":
                return code
        return fallback

    async def _error(self, code: str, *, recoverable: bool = True) -> None:
        self._error_sent = True
        await self._emit(
            "error.public",
            {"code": code, "recoverable": recoverable, "message_key": f"error.{code}"},
            self.turn_id,
        )

    async def _fail(self, code: str, reason: str) -> None:
        if not self._error_sent:
            await self._error(code)
        await self.stop(reason)

    async def _enforce_duration_limit(self, seconds: int) -> None:
        """Paid live sessions end at the user-chosen wall-clock limit (approximate cost guard)."""
        await asyncio.sleep(seconds)
        if self._active:
            logger.info("live session reached its duration limit")
            await self.stop("live_limit_reached")

    async def stop(self, reason: str = "user_stop") -> None:
        if not self._active:
            return
        self._active = False
        await self._state("stopping", reason)
        await self._diagnose_stop(reason)
        cancelled = self._gate.cancel_session(self.session_id)
        if cancelled:
            logger.info("cancelled %d pending approvals on stop", cancelled)
        if self._vehicle is not None:
            self._vehicle.cancel_session(self.session_id)
        for task in list(self._tool_tasks):
            task.cancel()
        for task in list(self._tool_tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        with contextlib.suppress(Exception):
            await self._provider.close()
        with contextlib.suppress(Exception):
            await self._bridge.close()
        for task in (
            self._events_task,
            self._monitor_task,
            self._limit_task,
            self._ready_task,
            self._keepalive_task,
            self._quiet_task,
            self._tone_task,
        ):
            if task is not None and task is not asyncio.current_task():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self._emotion.bind_session(None, None)
        if self._windower is not None:
            self._windower.clear()
        await self._state("stopped", reason)
        if self._on_stopped is not None:
            self._on_stopped()

    async def _monitor_bridge(self) -> None:
        await self._bridge.wait_until_closed(propagate_error=False)
        if not self._active:
            return
        # Anything that ends the media bridge while the session is on is the user's business:
        # a failure, or the provider closing the socket politely (which raises nothing).
        failed = self._bridge.state is VoiceBridgeState.FAILED
        logger.warning(
            "voice bridge ended: %s %s", self._bridge.state.value, type(self._bridge.error).__name__
        )
        if failed:
            await self._fail(self._failure_code("PROVIDER_UNAVAILABLE"), "bridge_failed")
        else:
            await self._fail(self._failure_code("PROVIDER_CLOSED"), "provider_closed")

    def _verdict(self) -> str | None:
        """Where a paid session stopped working, from the first layer to the last."""
        trace = self._trace
        if trace is None:
            return None
        if trace.failure:
            return trace.failure
        if self._mic_frames == 0:
            return "NO_MICROPHONE_AUDIO"
        if self._mic_signal_frames == 0:
            return "MICROPHONE_SILENT"
        if "ready" not in trace.milestones:
            return "PROVIDER_NOT_READY"
        if trace.audio_chunks_sent == 0:
            return "AUDIO_NOT_FORWARDED"
        answered = "output" in trace.milestones or self._tool_calls_seen > 0
        if "speech" not in trace.milestones and not answered:
            return "PROVIDER_HEARD_NO_SPEECH"
        return None if answered else "PROVIDER_NO_RESPONSE"

    def summary(self) -> dict[str, Any]:
        """Counts and milliseconds for the diagnostics log; no audio, text or arguments."""
        trace = self._trace
        data: dict[str, Any] = {
            "duration_ms": int((time.monotonic() - self._started_at) * 1000),
            "mic_frames": self._mic_frames,
            "mic_signal_frames": self._mic_signal_frames,
            "mic_peak": self._mic_peak,
            "mic_dropped": self._port.inbound_dropped,
            "mic_forwarded": max(0, self._port.inbound_forwarded - self._silence_frames),
            "silence_frames": self._silence_frames,
            "played_frames": self._port.outbound_frames,
            "user_transcripts": self._user_transcripts,
            "assistant_transcripts": self._assistant_transcripts,
            "tool_calls": self._tool_calls_seen,
            "backend_responses_total": int(getattr(self._provider, "backend_responses", 0)),
            # Counts only: which tones were estimated is never recorded.
            "style_notes_sent": self._conditioner.changes if self._conditioner else 0,
            "style_notes_cleared": self._conditioner.cleared if self._conditioner else 0,
            **self._marks,
        }
        if trace is not None:
            data |= {
                "sent_audio_chunks": trace.audio_chunks_sent,
                "sent_audio_bytes": trace.audio_bytes_sent,
                "sent_audio_peak": trace.audio_peak_sent,
                "received_audio_chunks": trace.audio_chunks_received,
                "closed_by_provider": int(trace.closed_by_provider),
                "sent_events": trace.event_counts(trace.sent),
                "received_events": trace.event_counts(trace.received),
                "provider_error_codes": ",".join(trace.errors),
                "delegations": trace.received["session.delegation.created"],
                "usage_seconds": trace.usage_seconds,
                "input_tokens": trace.input_tokens,
                "cached_tokens": trace.cached_tokens,
                "output_tokens": trace.output_tokens,
                **{f"{name}_ms": ms for name, ms in trace.milestones.items() if name != "closed"},
            }
        return data

    async def _diagnose_stop(self, reason: str) -> None:
        # Every session leaves its counts; only a paid provider gets a verdict.
        verdict = None
        if time.monotonic() - self._started_at >= MIN_DIAGNOSED_S:
            verdict = self._verdict()
        await self._emit(
            "session.summary",  # type: ignore[arg-type]  # diagnostics only, never sent to the UI
            self.summary() | {"reason": reason, "code": verdict},
            self.turn_id,
        )
        if verdict and not self._error_sent:
            await self._error(verdict)

    # ------------------------------------------------------------------ media
    def push_audio(self, frame: WireAudioFrame) -> None:
        if not self._active:
            return
        if not frame.end_of_stream:
            self._last_mic_at = time.monotonic()
            self._marks.setdefault("first_mic_ms", self._since_start_ms())
            self._marks["last_mic_ms"] = self._since_start_ms()
            self._mic_frames += 1
            peak = peak_of(frame.payload)
            self._mic_peak = max(self._mic_peak, peak)
            self._mic_signal_frames += peak > SIGNAL_PEAK
        if not self._port.push_inbound(frame):
            return
        if self._port.inbound_dropped:
            self._metrics.inbound_audio_dropped = self._port.inbound_dropped
        self._tap_emotion(frame)

    def _tap_emotion(self, frame: WireAudioFrame) -> None:
        """Non-blocking emotion fan-out; does nothing while emotion is off."""
        spec = self._emotion.input_spec
        if spec is None:
            if self._windower is not None:
                self._windower.clear()
                self._windower = None
            return
        if self._windower is None:
            if spec.sample_rate_hz != SAMPLE_RATE_HZ:
                return  # model input contract does not match capture: no resampling guesses
            assert spec.window_ms is not None and spec.hop_ms is not None
            self._windower = PcmWindower(
                sample_rate_hz=SAMPLE_RATE_HZ,
                window_ms=spec.window_ms,
                hop_ms=spec.hop_ms,
            )
        window = self._windower.push(
            frame.payload,
            timestamp_ms=frame.timestamp_ms,
            session_id=self.session_id,
            turn_id=self.turn_id,
        )
        if window is not None:
            self._emotion.submit(window)

    async def interrupt(self) -> dict[str, Any]:
        started = time.perf_counter()
        self._hold_silence_until = time.monotonic() + SILENCE_HOLD_AFTER_INTERRUPT_S
        outcome = await self._bridge.interrupt()
        cancelled = self._gate.cancel_turns_before(self.session_id, self._bridge.current_turn_id)
        self._emotion.bind_session(self.session_id, self.turn_id)
        if self._windower is not None:
            self._windower.clear()
        self._metrics.interruption.record((time.perf_counter() - started) * 1000.0)
        await self._state("listening", "interrupted")
        return {
            "interrupted_turn_id": outcome.interrupted_turn_id,
            "new_turn_id": outcome.new_turn_id,
            "locally_discarded_frames": outcome.locally_discarded_frames,
            "future_generation_cancelled": outcome.future_generation_cancelled,
            "playback_confirmed": outcome.playback_confirmed,
            "approvals_cancelled": cancelled,
        }

    async def input_text(self, text: str) -> ErrorCode | None:
        if not self._provider.descriptor.capabilities.text_input:
            return ErrorCode.CAPABILITY_UNSUPPORTED
        await self._provider.send_text(text)
        return None

    # ------------------------------------------------------------------ semantics
    async def _consume_events(self) -> None:
        async for event in self._provider.events():
            if not self._active:
                return
            if isinstance(event, TranscriptDelta):
                if event.speaker == "user":
                    self._user_transcripts += 1
                else:
                    self._assistant_transcripts += 1
                if event.speaker == "assistant":
                    self._assistant_at = time.monotonic()
                    self._mark_reply()
                    self._expect_quiet()
                    await self._state("speaking")
                await self._emit(
                    "transcript.delta",
                    {
                        "speaker": event.speaker,
                        "text_delta": event.text_delta[:2000],
                        "revision": event.revision,
                    },
                    self.turn_id,
                )
            elif isinstance(event, TranscriptFinal):
                if event.speaker == "user":
                    self._user_transcripts += 1
                else:
                    self._assistant_transcripts += 1
                    self._mark_reply()
                await self._emit(
                    "transcript.final",
                    {"speaker": event.speaker, "text": event.text[:2000]},
                    self.turn_id,
                )
            elif isinstance(event, ToolCallProposed):
                self._tool_calls_seen += 1
                self._marks.setdefault("tool_call_ms", self._since_start_ms())
                self._spawn_tool(event)
            elif isinstance(event, ToolCallCancelled):
                # Provider withdrew the call: its approval must not be usable any more.
                self._withdrawn_calls.add(event.call_id)
                if len(self._withdrawn_calls) > 256:
                    self._withdrawn_calls.pop()
                self._gate.cancel_call(self.session_id, event.call_id)
            elif isinstance(event, ResponseDone):
                await self._state("listening")
            elif await self._provider_failed(event):  # ProviderFailure
                return
        if self._active:
            await self._provider_went_quiet()

    async def _provider_failed(self, event: ProviderFailure) -> bool:
        """Handle a provider error; True means stop reading its events."""
        if event.code == "guidance_rejected":
            # Only the speaking style is affected; the conversation goes on unchanged.
            logger.warning("provider rejected a speaking-style note")
            if self._conditioner is not None:
                await self._conditioner.rejected()
            return False
        if event.code == "BACKEND_BUDGET_EXCEEDED":
            await self.stop("live_limit_reached")
            return True
        if event.code == "BACKEND_BUDGET_REACHED":
            self._budget_reached = True
            if not self._tool_tasks:
                await self.stop("live_limit_reached")
                return True
            return False  # let the pending approval finish, then stop
        code = ErrorCode(self._failure_code("PROVIDER_UNAVAILABLE"))
        if event.code == "responses_validation_failed":
            code = ErrorCode.TOOL_BACKEND_UNAVAILABLE
        elif event.code == "backend_response_failed":
            code = ErrorCode.TOOL_FAILED
        logger.warning("provider reported error code %s", event.code[:64])
        await self._error(code.value, recoverable=event.recoverable)
        if code is ErrorCode.TOOL_BACKEND_UNAVAILABLE:
            await self._state("listening", "tool_backend_rejected")  # new capabilities
        return False

    async def _provider_went_quiet(self) -> None:
        """The provider's event stream ended while the session is on.

        A polite close of the socket raises nothing, and the bridge stays up as long as the
        microphone pump is waiting - so without this the session would look alive and do
        nothing. A real failure is left to the bridge monitor, which names it.
        """
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._bridge.wait_until_closed(propagate_error=False), 0.5)
        if self._active and self._bridge.state is not VoiceBridgeState.FAILED:
            await self._fail(self._failure_code("PROVIDER_CLOSED"), "provider_closed")

    def _expect_quiet(self) -> None:
        if not self._continuous:
            return
        if self._quiet_task is not None:
            self._quiet_task.cancel()
        self._quiet_task = asyncio.create_task(self._listen_after_quiet(), name="relay-live-quiet")

    async def _listen_after_quiet(self) -> None:
        await asyncio.sleep(SPOKEN_QUIET_S)
        if self._active:
            await self._state("listening")

    def _mark_reply(self) -> None:
        """First assistant words after the first tool result reached the provider."""
        if "tool_result_ms" in self._marks:
            self._marks.setdefault("spoken_after_result_ms", self._since_start_ms())

    def _spawn_tool(self, event: ToolCallProposed) -> None:
        if len(self._tool_tasks) >= MAX_CONCURRENT_TOOL_CALLS:
            logger.warning("tool call rejected: concurrency limit")
            task = asyncio.create_task(self._reject_busy(event))
        else:
            task = asyncio.create_task(self._handle_tool(event, self.turn_id))
        self._tool_tasks.add(task)
        task.add_done_callback(self._tool_done)

    def _tool_done(self, task: asyncio.Task[None]) -> None:
        self._tool_tasks.discard(task)
        if self._budget_reached and self._active and not self._tool_tasks:
            self._budget_stop = asyncio.create_task(self.stop("live_limit_reached"))

    async def _reject_busy(self, event: ToolCallProposed) -> None:
        await self._provider.submit_tool_result(
            event.call_id, {"ok": False, "error_code": ErrorCode.TOOL_FAILED.value}
        )

    async def _handle_tool(self, event: ToolCallProposed, turn_id: int) -> None:
        prompt_key, target = summarize_call(event.name, event.arguments)
        await self._emit(
            "tool.proposed",
            {
                "call_id": event.call_id,
                "tool_name": event.name[:64],
                "summary_key": prompt_key,
                "target": target,
            },
            turn_id,
        )
        await self._stage(event.call_id, event.name, "received")
        await self._state("thinking")
        outcome = await self._tools.execute(
            ToolCallRequest(
                session_id=self.session_id,
                turn_id=turn_id,
                call_id=event.call_id,
                name=event.name,
                arguments=dict(event.arguments),
            )
        )
        await self._emit(
            "tool.completed",
            {
                "call_id": outcome.call_id,
                "tool_name": outcome.tool_name[:64],
                "outcome": outcome.outcome,
                "error_code": outcome.error_code.value if outcome.error_code else None,
                "public_result": outcome.public_result,
            },
            turn_id,
        )
        await self._stage(outcome.call_id, outcome.tool_name, f"executed_{outcome.outcome}")
        if outcome.outcome == "succeeded" and outcome.tool_name == "tasks.add":
            # The runtime pushes the persisted list itself: the Tasks panel must not depend on
            # the UI remembering to ask after a voice-driven change.
            await self._emit(
                "tasks.snapshot", {"tasks": (await self._tools.tasks_snapshot())[:50]}, turn_id
            )
            await self._stage(outcome.call_id, outcome.tool_name, "tasks_snapshot_sent")
        if self._budget_reached:
            # Delivering the result would start another paid backend response.
            await self._stage(outcome.call_id, outcome.tool_name, "result_not_delivered")
        elif self._active and outcome.call_id not in self._withdrawn_calls:
            delivered = await self._provider.submit_tool_result(
                outcome.call_id, outcome.provider_output
            )
            if delivered:
                self._marks.setdefault("tool_result_ms", self._since_start_ms())
            await self._stage(
                outcome.call_id,
                outcome.tool_name,
                "result_sent" if delivered else "result_not_delivered",
            )
            if not delivered:
                logger.info("tool result was not delivered (stale or duplicate call)")

    async def _stage(self, call_id: str, tool_name: str, stage: str) -> None:
        """Privacy-safe pipeline trace: ids, tool name and a fixed stage word only."""
        await self._emit(
            "tool.stage",
            {"call_id": call_id, "tool_name": tool_name[:64], "stage": stage},
            self.turn_id,
        )
