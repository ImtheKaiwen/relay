"""Relay UI <-> runtime contract v1.0 (Python side).

Source of truth: ``packages/contracts/schemas/v1``. These pydantic models are kept
in lock-step with the JSON Schemas by ``tests/test_contract_fixtures.py``, which
validates the shared fixtures against both.
"""

from __future__ import annotations

import itertools
import json
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

SCHEMA_VERSION: Final[str] = "1.0"
MAX_TEXT: Final[int] = 2000
MAX_JSON_FRAME_BYTES: Final[int] = 16 * 1024


class ErrorCode(StrEnum):
    """Public error codes (03 §8). Never carry secrets or raw tracebacks."""

    KEY_INVALID = "KEY_INVALID"
    KEY_MISSING = "KEY_MISSING"
    MODEL_UNSUPPORTED = "MODEL_UNSUPPORTED"
    MODEL_NOT_AUTHORIZED = "MODEL_NOT_AUTHORIZED"
    MIC_DENIED = "MIC_DENIED"
    LOCAL_AUTH_FAILED = "LOCAL_AUTH_FAILED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    SIDECAR_START_FAILED = "SIDECAR_START_FAILED"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    APPROVAL_NOT_PENDING = "APPROVAL_NOT_PENDING"
    APPROVAL_BINDING_MISMATCH = "APPROVAL_BINDING_MISMATCH"
    TOOL_DENIED = "TOOL_DENIED"
    TOOL_UNKNOWN = "TOOL_UNKNOWN"
    TOOL_INVALID_ARGUMENTS = "TOOL_INVALID_ARGUMENTS"
    TOOL_FAILED = "TOOL_FAILED"
    SANDBOX_UNAVAILABLE = "SANDBOX_UNAVAILABLE"
    AUDIO_FORMAT_UNSUPPORTED = "AUDIO_FORMAT_UNSUPPORTED"
    AUDIO_BACKPRESSURE = "AUDIO_BACKPRESSURE"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    SCHEMA_VERSION_UNSUPPORTED = "SCHEMA_VERSION_UNSUPPORTED"
    RATE_LIMITED = "RATE_LIMITED"
    SESSION_NOT_ACTIVE = "SESSION_NOT_ACTIVE"
    SESSION_ALREADY_ACTIVE = "SESSION_ALREADY_ACTIVE"
    CAPABILITY_UNSUPPORTED = "CAPABILITY_UNSUPPORTED"
    EMOTION_MODE_BLOCKED = "EMOTION_MODE_BLOCKED"
    EMOTION_CONSENT_REQUIRED = "EMOTION_CONSENT_REQUIRED"
    LIVE_CONSENT_REQUIRED = "LIVE_CONSENT_REQUIRED"
    LIVE_LIMIT_REACHED = "LIVE_LIMIT_REACHED"
    TOOL_BACKEND_UNAVAILABLE = "TOOL_BACKEND_UNAVAILABLE"
    VEHICLE_UNSUPPORTED = "VEHICLE_UNSUPPORTED"
    VEHICLE_NOT_READY = "VEHICLE_NOT_READY"
    VEHICLE_BUSY = "VEHICLE_BUSY"
    VEHICLE_TIMEOUT = "VEHICLE_TIMEOUT"
    VEHICLE_UNAVAILABLE = "VEHICLE_UNAVAILABLE"
    VEHICLE_REQUEST_UNKNOWN = "VEHICLE_REQUEST_UNKNOWN"
    PROVIDER_QUOTA = "PROVIDER_QUOTA"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_CLOSED = "PROVIDER_CLOSED"
    NO_MICROPHONE_AUDIO = "NO_MICROPHONE_AUDIO"
    MICROPHONE_SILENT = "MICROPHONE_SILENT"
    AUDIO_NOT_FORWARDED = "AUDIO_NOT_FORWARDED"
    PROVIDER_NOT_READY = "PROVIDER_NOT_READY"
    PROVIDER_HEARD_NO_SPEECH = "PROVIDER_HEARD_NO_SPEECH"
    PROVIDER_NO_RESPONSE = "PROVIDER_NO_RESPONSE"
    INTERNAL = "INTERNAL"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False)


Text = Annotated[str, Field(max_length=MAX_TEXT)]
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:\-]+$")]


# --------------------------------------------------------------------------- commands
class AuthPayload(_Strict):
    token: Annotated[str, Field(min_length=32, max_length=256)]


class LiveConsent(_Strict):
    """User acknowledged the paid-live cost notice and chose a hard duration limit."""

    notice_version: Annotated[str, Field(pattern=r"^live-cost-v[0-9]+$", max_length=32)]
    max_duration_s: Annotated[int, Field(ge=15, le=120)]


class SessionStartPayload(_Strict):
    provider_id: Identifier
    model_id: Identifier
    live_consent: LiveConsent | None = None


class EmptyPayload(_Strict):
    pass


class InputTextPayload(_Strict):
    text: Annotated[str, Field(min_length=1, max_length=500)]


class ApprovalRespondPayload(_Strict):
    approval_id: Identifier
    decision: Literal["approve", "deny"]
    params_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class EmotionSetModePayload(_Strict):
    mode: Literal["off", "visual_only", "adaptive"]
    consent_version: Annotated[str, Field(min_length=1, max_length=32)]
    local_analysis_consent: bool
    share_with_provider_consent: bool


Percent = Annotated[float, Field(ge=0, le=100)]
Name = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[a-z_.]+$")]


class VehicleAnswer(_Strict):
    """What the UI's VehicleController answered to one command."""

    ok: bool
    changed: bool | None = None
    targets: Annotated[list[Name], Field(max_length=32)] | None = None
    error: Literal["invalid_command", "invalid_value", "unsupported", "not_ready"] | None = None
    target: Name | None = None


class VehicleOpening(_Strict):
    current: Percent
    target: Percent


class VehicleStatePayload(_Strict):
    ready: bool
    visible: bool
    driver_side: Literal["left", "right"]
    openings: Annotated[dict[Name, VehicleOpening], Field(max_length=16)]
    lights: Annotated[dict[Name, bool], Field(max_length=8)]
    view: Name | None


class VehicleResultPayload(_Strict):
    protocol: Literal["vehicle/1"]
    session_id: Identifier
    vehicle_request_id: Identifier
    results: Annotated[list[VehicleAnswer], Field(max_length=8)]
    state: VehicleStatePayload


COMMAND_PAYLOADS: Final[dict[str, type[_Strict]]] = {
    "auth": AuthPayload,
    "session.start": SessionStartPayload,
    "session.stop": EmptyPayload,
    "session.interrupt": EmptyPayload,
    "session.input_text": InputTextPayload,
    "approval.respond": ApprovalRespondPayload,
    "emotion.set_mode": EmotionSetModePayload,
    "tasks.list": EmptyPayload,
    "catalog.get": EmptyPayload,
    "runtime.ping": EmptyPayload,
    "vehicle.result": VehicleResultPayload,
}


class CommandEnvelope(_Strict):
    schema_version: Literal["1.0"]
    request_id: Identifier
    type: str
    payload: dict[str, Any]

    @field_validator("type")
    @classmethod
    def _known_type(cls, value: str) -> str:
        if value not in COMMAND_PAYLOADS:
            raise ValueError("unknown command type")
        return value

    def typed_payload(self) -> _Strict:
        return COMMAND_PAYLOADS[self.type].model_validate(self.payload)


class ContractError(Exception):
    def __init__(self, code: ErrorCode, message: str = "") -> None:
        super().__init__(message or code.value)
        self.code = code


def parse_command(raw: str | bytes) -> tuple[CommandEnvelope, _Strict]:
    """Strictly decode one UI command frame (size, version, type, payload)."""
    if len(raw) > MAX_JSON_FRAME_BYTES:
        raise ContractError(ErrorCode.SCHEMA_INVALID, "frame too large")
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise ContractError(ErrorCode.SCHEMA_INVALID, "invalid json") from error
    if not isinstance(data, dict):
        raise ContractError(ErrorCode.SCHEMA_INVALID, "frame must be an object")
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ContractError(ErrorCode.SCHEMA_VERSION_UNSUPPORTED)
    try:
        envelope = CommandEnvelope.model_validate(data)
        return envelope, envelope.typed_payload()
    except ValidationError as error:
        raise ContractError(ErrorCode.SCHEMA_INVALID, "schema validation failed") from error


# --------------------------------------------------------------------------- events
EventType = Literal[
    "auth.ok",
    "command.result",
    "session.state",
    "transcript.delta",
    "transcript.final",
    "tool.proposed",
    "approval.requested",
    "approval.resolved",
    "tool.completed",
    "tool.stage",
    "runtime.health",
    "error.public",
    "emotion.status",
    "emotion.observation",
    "emotion.guidance",
    "tasks.snapshot",
    "catalog.snapshot",
    "vehicle.command",
]


class EventEnvelope(_Strict):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    event_id: str
    session_id: str | None
    turn_id: int | None
    sequence: int = Field(ge=0)
    timestamp_utc: str
    type: EventType
    payload: dict[str, Any]


class EventSequencer:
    """Per-connection monotonic sequence + unique event ids."""

    def __init__(self) -> None:
        self._counter = itertools.count()

    def make(
        self,
        event_type: EventType,
        payload: dict[str, Any],
        *,
        session_id: str | None = None,
        turn_id: int | None = None,
    ) -> EventEnvelope:
        return EventEnvelope(
            event_id=f"evt-{uuid.uuid4().hex[:20]}",
            session_id=session_id,
            turn_id=turn_id,
            sequence=next(self._counter),
            timestamp_utc=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            type=event_type,
            payload=payload,
        )


def error_payload(code: ErrorCode, *, recoverable: bool = True) -> dict[str, Any]:
    return {"code": code.value, "recoverable": recoverable, "message_key": f"error.{code.value}"}
