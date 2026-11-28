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
from relay_runtime.emotion.engine import EmotionEngine, PcmWindower
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.providers.base import (
    RealtimeProvider,
    ResponseDone,
    ToolCallCancelled,
    ToolCallProposed,
    TranscriptDelta,
    TranscriptFinal,
)
from relay_runtime.tools.tasks import summarize_call
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice.desktop_port import DesktopMediaPort

logger = logging.getLogger(__name__)

MAX_CONCURRENT_TOOL_CALLS: Final[int] = 4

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
        await self._bridge.start()
        self._active = True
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
        await self._state("ready")
        await self._state("listening")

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
        for task in (self._events_task, self._monitor_task, self._limit_task):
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
        if self._active and self._bridge.state is VoiceBridgeState.FAILED:
            logger.warning("voice bridge failed: %s", type(self._bridge.error).__name__)
            await self._emit(
                "error.public",
                {
                    "code": ErrorCode.PROVIDER_UNAVAILABLE.value,
                    "recoverable": True,
                    "message_key": "error.PROVIDER_UNAVAILABLE",
                },
                self.turn_id,
            )
            await self.stop("bridge_failed")

    # ------------------------------------------------------------------ media
    def push_audio(self, frame: WireAudioFrame) -> None:
        if not self._active:
            return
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
                if event.speaker == "assistant":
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
                await self._emit(
                    "transcript.final",
                    {"speaker": event.speaker, "text": event.text[:2000]},
                    self.turn_id,
                )
            elif isinstance(event, ToolCallProposed):
                self._spawn_tool(event)
            elif isinstance(event, ToolCallCancelled):
                # Provider withdrew the call: its approval must not be usable any more.
                self._withdrawn_calls.add(event.call_id)
                if len(self._withdrawn_calls) > 256:
                    self._withdrawn_calls.pop()
                self._gate.cancel_call(self.session_id, event.call_id)
            elif isinstance(event, ResponseDone):
                await self._state("listening")
            else:  # ProviderFailure
                if event.code == "BACKEND_BUDGET_EXCEEDED":
                    await self.stop("live_limit_reached")
                    return
                if event.code == "BACKEND_BUDGET_REACHED":
                    self._budget_reached = True
                    if not self._tool_tasks:
                        await self.stop("live_limit_reached")
                        return
                    continue  # let the pending approval finish, then stop
                code = ErrorCode.PROVIDER_UNAVAILABLE
                if event.code == "responses_validation_failed":
                    code = ErrorCode.TOOL_BACKEND_UNAVAILABLE
                elif event.code == "backend_response_failed":
                    code = ErrorCode.TOOL_FAILED
                logger.warning("provider reported error code %s", event.code[:64])
                await self._emit(
                    "error.public",
                    {
                        "code": code.value,
                        "recoverable": event.recoverable,
                        "message_key": f"error.{code.value}",
                    },
                    self.turn_id,
                )
                if code is ErrorCode.TOOL_BACKEND_UNAVAILABLE:
                    await self._state("listening", "tool_backend_rejected")  # new capabilities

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
