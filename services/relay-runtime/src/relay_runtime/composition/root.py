"""Composition root: wires storage, Agent tools, approvals, providers, voice and emotion.

This is the only place that knows concrete classes. Identity (tenant/user/session)
is created here from trusted runtime state, never from UI or model text.
"""

from __future__ import annotations

import logging
import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from relay_runtime import __version__
from relay_runtime.agent.tool_runtime import LOCAL_USER, RelayToolRuntime
from relay_runtime.approvals.gate import ApprovalEvent, InteractiveApprovalGate
from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.contracts.envelope import (
    ApprovalRespondPayload,
    CommandEnvelope,
    EmotionSetModePayload,
    ErrorCode,
    EventType,
    InputTextPayload,
    SessionStartPayload,
    VehicleResultPayload,
)
from relay_runtime.emotion.adapters.fake import FakeEmotionAdapter
from relay_runtime.emotion.adapters.ser_v5 import (
    ALLOWED_HOPS_MS,
    DEFAULT_RUNTIME_HOP_MS,
    SerV5Adapter,
)
from relay_runtime.emotion.contract import EmotionMode
from relay_runtime.emotion.engine import EmotionEngine, EmotionEvent, ModeRequest
from relay_runtime.emotion.inference import EmotionModelAdapter, UnavailableAdapter
from relay_runtime.ipc.ws_server import UiConnection
from relay_runtime.observability.diagnostics import Diagnostics
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.observability.redaction import GLOBAL_SECRETS
from relay_runtime.providers.catalog import LiveBudget, ProviderCatalog
from relay_runtime.storage.tasks_repository import TasksRepository
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice.session import LiveSession

logger = logging.getLogger(__name__)


class SecretHolder:
    """In-memory only; filled by the Rust host over the private control channel."""

    def __init__(self) -> None:
        self._openai_key: str | None = None

    def set_openai_key(self, value: str) -> None:
        if self._openai_key:
            GLOBAL_SECRETS.unregister(self._openai_key)
        self._openai_key = value
        GLOBAL_SECRETS.register(value)

    def clear(self) -> None:
        if self._openai_key:
            GLOBAL_SECRETS.unregister(self._openai_key)
        self._openai_key = None

    def openai_key(self) -> str | None:
        return self._openai_key


def _env_int(name: str, default: int) -> int:
    """Developer tuning knob; invalid values fall back to the default instead of failing."""
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True, slots=True)
class RuntimeOptions:
    data_dir: Path
    # Live (paid) providers may be offered; each session still needs explicit user
    # consent with a duration limit and a per-run budget (providers/catalog.py).
    allow_live: bool = False
    emotion_dev_preview: bool = False
    # Local emotion model folder. None => emotion stays "unavailable" (MODEL_NOT_PROVIDED).
    emotion_model_dir: Path | None = None
    emotion_python: str | None = None
    approval_ttl_s: float = 60.0
    # Deployment policy gate for emotion inference (see emotion/engine.py).
    emotion_allowed: bool = True
    allow_fake: bool = True
    live_budget: LiveBudget | None = None


class RuntimeApp:
    def __init__(self, options: RuntimeOptions) -> None:
        options.data_dir.mkdir(parents=True, exist_ok=True)
        self.options = options
        self.metrics = RuntimeMetrics()
        self.secrets = SecretHolder()
        self.repository = TasksRepository(options.data_dir / "relay.db")
        self.diagnostics = Diagnostics(options.data_dir)
        self.diagnostics.record(
            "runtime.started",
            database=str((options.data_dir / "relay.db").resolve()),
            version=__version__,
        )
        self.approval_gate = InteractiveApprovalGate(
            self._publish_approval, ttl_seconds=options.approval_ttl_s
        )
        self.vehicle = VehicleBridge(
            self._publish_vehicle,
            approval_pending=self.approval_gate.has_pending,
            record_round_trip=self.metrics.vehicle_round_trip.record,
        )
        self.tools = RelayToolRuntime(
            repository=self.repository,
            approval_gate=self.approval_gate,
            metrics=self.metrics,
            vehicle=self.vehicle,
        )
        self.catalog = ProviderCatalog(
            allow_live=options.allow_live,
            allow_fake=options.allow_fake,
            budget=options.live_budget,
            get_api_key=self.secrets.openai_key,
            tool_schemas=self.tools.provider_tool_schemas,
        )
        adapter_factory: Callable[[], EmotionModelAdapter]
        infer_timeout_s, load_timeout_s = 1.0, 10.0
        if options.emotion_dev_preview:
            adapter_factory = FakeEmotionAdapter
            source = "test_fake_adapter"
        elif options.emotion_model_dir is not None:
            model_dir = options.emotion_model_dir
            hop_ms = _env_int("RELAY_EMOTION_HOP_MS", DEFAULT_RUNTIME_HOP_MS)
            if hop_ms not in ALLOWED_HOPS_MS:
                hop_ms = DEFAULT_RUNTIME_HOP_MS
            threads = _env_int("RELAY_EMOTION_THREADS", 1)
            python = options.emotion_python
            adapter_factory = lambda: SerV5Adapter(  # noqa: E731
                model_dir, hop_ms=hop_ms, threads=threads, python=python
            )
            source = "local_emotion_model"
            # int8 model: ~0.2-0.45 s per 0.5 s step on one thread (vendor numbers); allow headroom
            # for a busy laptop, and a cold-start load of the ONNX sessions.
            infer_timeout_s, load_timeout_s = 2.0, 60.0
        else:
            adapter_factory = UnavailableAdapter
            source = "local_emotion_model"
        self.emotion = EmotionEngine(
            adapter_factory,
            self._publish_emotion,
            metrics=self.metrics,
            source=source,  # type: ignore[arg-type]
            inference_timeout_s=infer_timeout_s,
            load_timeout_s=load_timeout_s,
            allowed=options.emotion_allowed,
        )
        self.connection: UiConnection | None = None
        self.session: LiveSession | None = None

    def on_credentials_changed(self) -> None:
        """Key added/changed/removed through the control channel: push a fresh catalog.

        Model selectability depends on the key. Without this push the UI keeps the stale
        ``KEY_MISSING`` snapshot it fetched at connect time (WP-04.1 root cause).
        """
        self._send("catalog.snapshot", self.catalog.snapshot())

    # ------------------------------------------------------------------ outbound
    def _send(
        self,
        event_type: EventType,
        payload: dict[str, Any],
        *,
        session_id: str | None = None,
        turn_id: int | None = None,
    ) -> None:
        if self.connection is not None:
            self.connection.send_event(event_type, payload, session_id=session_id, turn_id=turn_id)

    def _diagnose(self, event_type: str, data: dict[str, Any], session: list[LiveSession]) -> None:
        match event_type:
            case "tool.stage":
                self.diagnostics.record(
                    event_type, tool_name=data["tool_name"], stage=data["stage"]
                )
            case "tool.completed":
                self.diagnostics.record(
                    event_type,
                    tool_name=data["tool_name"],
                    outcome=data["outcome"],
                    code=data["error_code"],
                )
            case "tasks.snapshot":
                self.diagnostics.record(event_type, count=len(data["tasks"]))
            case "error.public":
                self.diagnostics.record(event_type, code=data["code"])
            case "session.summary":
                self.diagnostics.record(event_type, **data)
            case "session.state" if data["state"] in {"ready", "stopped"}:
                capabilities = data.get("capabilities") or {}
                self.diagnostics.record(
                    event_type,
                    state=data["state"],
                    reason=data["reason"],
                    tool_mode=capabilities.get("tool_mode"),
                    **(session[0].provider_summary() if session else {}),
                )
            case _:
                pass  # transcripts, emotion and audio are never recorded

    async def _publish_approval(self, event: ApprovalEvent) -> None:
        self.diagnostics.record(event.kind, status=event.payload.get("status"))
        self._send(event.kind, event.payload, session_id=event.session_id, turn_id=event.turn_id)  # type: ignore[arg-type]

    def _publish_vehicle(self, session_id: str, turn_id: int, payload: dict[str, Any]) -> bool:
        """Only the UI of the session that proposed the call receives it."""
        if self.connection is None or self.session is None or self.session.session_id != session_id:
            return False
        self._send("vehicle.command", payload, session_id=session_id, turn_id=turn_id)
        return True

    async def _publish_emotion(self, event: EmotionEvent) -> None:
        self._send(event.kind, event.payload, session_id=event.session_id, turn_id=event.turn_id)
        if self.session is not None and event.observation is not None:
            await self.session.on_emotion(event.observation)

    def _result(
        self, request_id: str, ok: bool, error: ErrorCode | None = None, **data: Any
    ) -> None:
        payload: dict[str, Any] = {
            "request_id": request_id,
            "ok": ok,
            "error_code": error.value if error else None,
        }
        if data:
            payload["data"] = data
        self._send("command.result", payload)

    # ------------------------------------------------------------------ handler API
    async def on_connected(self, connection: UiConnection) -> None:
        self.connection = connection
        self._send("runtime.health", {"component": "runtime", "status": "healthy", "code": None})
        self._send("emotion.status", self.emotion.status_payload())

    async def on_disconnected(self, connection: UiConnection) -> None:
        if self.connection is connection:
            self.connection = None
            if self.session is not None:
                # UI gone: stop media, cancel approvals (no orphan side effects).
                await self.session.stop("ui_disconnected")
                self.session = None

    def on_audio(self, connection: UiConnection, frame: WireAudioFrame) -> None:
        if self.session is not None and connection is self.connection:
            self.session.push_audio(frame)

    async def on_command(
        self, connection: UiConnection, envelope: CommandEnvelope, payload: Any
    ) -> None:
        if connection is not self.connection:
            return
        rid = envelope.request_id
        match envelope.type:
            case "runtime.ping":
                self._result(rid, True, runtime_version=__version__)
            case "catalog.get":
                self._send("catalog.snapshot", self.catalog.snapshot())
                self._result(rid, True)
            case "tasks.list":
                tasks = await self.repository.list(LOCAL_USER)
                self._send("tasks.snapshot", {"tasks": [t.public() for t in tasks]})
                self._result(rid, True)
            case "session.start":
                assert isinstance(payload, SessionStartPayload)
                await self._start_session(rid, payload)
            case "session.stop":
                if self.session is None:
                    self._result(rid, False, ErrorCode.SESSION_NOT_ACTIVE)
                    return
                session, self.session = self.session, None
                await session.stop("user_stop")
                self._result(rid, True)
            case "session.interrupt":
                if self.session is None:
                    self._result(rid, False, ErrorCode.SESSION_NOT_ACTIVE)
                    return
                outcome = await self.session.interrupt()
                self._result(rid, True, **outcome)
            case "session.input_text":
                assert isinstance(payload, InputTextPayload)
                if self.session is None:
                    self._result(rid, False, ErrorCode.SESSION_NOT_ACTIVE)
                    return
                error = await self.session.input_text(payload.text)
                self._result(rid, error is None, error)
            case "approval.respond":
                assert isinstance(payload, ApprovalRespondPayload)
                if self.session is None:
                    self._result(rid, False, ErrorCode.SESSION_NOT_ACTIVE)
                    return
                outcome = self.approval_gate.resolve(
                    approval_id=payload.approval_id,
                    decision=payload.decision,
                    params_hash_echo=payload.params_hash,
                    session_id=self.session.session_id,
                )
                self._result(rid, outcome.ok, outcome.error)
            case "vehicle.result":
                assert isinstance(payload, VehicleResultPayload)
                session = self.session
                accepted = (
                    session is not None
                    and payload.session_id == session.session_id
                    and self.vehicle.resolve(
                        session.session_id,
                        payload.vehicle_request_id,
                        payload.model_dump(include={"results", "state"}, exclude_none=True),
                    )
                )
                self._result(rid, accepted, None if accepted else ErrorCode.VEHICLE_REQUEST_UNKNOWN)
            case "emotion.set_mode":
                assert isinstance(payload, EmotionSetModePayload)
                await self._set_emotion_mode(rid, payload)
            case _:
                self._result(rid, False, ErrorCode.SCHEMA_INVALID)

    async def _set_emotion_mode(self, rid: str, payload: EmotionSetModePayload) -> None:
        result = await self.emotion.set_mode(
            ModeRequest(
                mode=EmotionMode(payload.mode),
                consent_version=payload.consent_version,
                local_analysis_consent=payload.local_analysis_consent,
                share_with_provider_consent=payload.share_with_provider_consent,
            )
        )
        if self.session is not None:
            await self.session.refresh_guidance()
        self._send("emotion.status", self.emotion.status_payload())
        self._result(rid, result.ok, result.error, mode=result.mode.value)

    async def _start_session(self, rid: str, payload: SessionStartPayload) -> None:
        if self.session is not None:
            self._result(rid, False, ErrorCode.SESSION_ALREADY_ACTIVE)
            return
        session_id = f"ses-{secrets.token_hex(10)}"
        selection = self.catalog.select(
            payload.provider_id,
            payload.model_id,
            session_id=session_id,
            live_consent=payload.live_consent,
        )
        if selection.provider is None:
            self._result(rid, False, selection.error)
            return
        connection = self.connection
        assert connection is not None
        started: list[LiveSession] = []

        async def emit(event_type: EventType, data: dict[str, Any], turn_id: int | None) -> None:
            self._diagnose(event_type, data, started)
            if str(event_type) == "session.summary":
                return  # written to the local diagnostics log only
            self._send(event_type, data, session_id=session_id, turn_id=turn_id)

        session = LiveSession(
            session_id=session_id,
            provider=selection.provider,
            tool_runtime=self.tools,
            approval_gate=self.approval_gate,
            emotion=self.emotion,
            emit=emit,
            send_audio=connection.send_audio,
            clear_audio=connection.clear_audio,
            metrics=self.metrics,
            max_duration_s=selection.max_duration_s,
            on_stopped=self._session_stopped,
            vehicle=self.vehicle,
        )
        self.session = session
        started.append(session)
        self.diagnostics.record(
            "session.requested", provider_id=payload.provider_id, model_id=payload.model_id
        )
        try:
            await session.start()
        except Exception:
            logger.exception("session start failed")
            self.session = None
            await selection.provider.close()
            self._result(rid, False, ErrorCode.PROVIDER_UNAVAILABLE)
            return
        self._result(rid, True, session_id=session_id)

    def _session_stopped(self) -> None:
        """Session ended on its own (limit, provider close): free the slot, no auto-retry."""
        self.session = None
        self._send("catalog.snapshot", self.catalog.snapshot())

    # ------------------------------------------------------------------ health/shutdown
    def health(self) -> dict[str, Any]:
        return {
            "status": "healthy",
            "runtime_version": __version__,
            "ui_connected": self.connection is not None,
            "session_active": self.session is not None,
            "pending_approvals": self.approval_gate.pending_count,
            "emotion": {
                "mode": self.emotion.mode.value,
                "model_state": self.emotion.model_state.value,
                "queue_depth": self.emotion.queue_depth,
            },
            "api_key_configured": self.secrets.openai_key() is not None,
            "metrics": self.metrics.snapshot(),
        }

    async def shutdown(self) -> None:
        if self.session is not None:
            await self.session.stop("shutdown")
            self.session = None
        await self.emotion.close()
        self.secrets.clear()
        self.repository.close()
