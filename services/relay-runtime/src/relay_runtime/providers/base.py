"""Relay-owned realtime provider port (composition boundary, 02 §7).

A provider has two independent channels:

* ``media`` — a kaiwen-gateway ``AIRealtimeMediaPort`` carried by the Gateway
  ``VoiceBridgeSession`` (binary audio, bounded, interruptible);
* ``events()`` — low-frequency *semantic* events (transcripts, tool proposals)
  canonicalised here so provider wire formats never reach the UI (03 §9).

Tool proposals are only proposals: execution authority stays in kaiwen-agent.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

from kaiwen_gateway.modules.voice import AIRealtimeMediaPort

from relay_runtime.providers.pricing import ModelPricing


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    audio_in: bool
    audio_out: bool
    tool_calling: bool
    text_input: bool
    transcripts: bool
    interruption: bool
    emotion_context_insertion: bool = False  # never assumed (09 §8)


VerificationStatus = Literal["test_only", "verified_live", "not_verified", "blocked"]


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    transport: str
    models: tuple[str, ...]
    capabilities: ProviderCapabilities
    verification: VerificationStatus
    requires_api_key: bool
    blocked_reason: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)
    pricing: tuple[ModelPricing, ...] = field(default_factory=tuple)
    live: bool = False  # paid upstream traffic: requires per-session live consent

    def pricing_for(self, model_id: str) -> ModelPricing | None:
        return next((p for p in self.pricing if p.model_id == model_id), None)

    def public(self) -> dict[str, Any]:
        caps = self.capabilities
        return {
            "provider_id": self.provider_id,
            "display_name": self.display_name,
            "transport": self.transport,
            "models": list(self.models),
            "capabilities": {
                "audio_in": caps.audio_in,
                "audio_out": caps.audio_out,
                "tool_calling": caps.tool_calling,
                "text_input": caps.text_input,
                "transcripts": caps.transcripts,
                "interruption": caps.interruption,
                "emotion_context_insertion": caps.emotion_context_insertion,
            },
            "verification": self.verification,
            "requires_api_key": self.requires_api_key,
            "blocked_reason": self.blocked_reason,
            # Only source-dated official prices (providers/pricing.py); never guessed.
            "pricing": [p.public() for p in self.pricing] if self.pricing else None,
        }


# ----------------------------------------------------------------- semantic events
@dataclass(frozen=True, slots=True)
class TranscriptDelta:
    speaker: Literal["user", "assistant"]
    text_delta: str
    revision: int


@dataclass(frozen=True, slots=True)
class TranscriptFinal:
    speaker: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True, slots=True)
class ToolCallProposed:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCallCancelled:
    """Provider says the call can no longer take a result (barge-in or session end)."""

    call_id: str
    reason: Literal["turn_interrupted", "session_closed", "backend_failed"]


@dataclass(frozen=True, slots=True)
class ResponseDone:
    status: Literal["completed", "cancelled", "failed"]


@dataclass(frozen=True, slots=True)
class ProviderFailure:
    code: str
    recoverable: bool


ProviderEvent = (
    TranscriptDelta
    | TranscriptFinal
    | ToolCallProposed
    | ToolCallCancelled
    | ResponseDone
    | ProviderFailure
)


@runtime_checkable
class RealtimeProvider(Protocol):
    @property
    def descriptor(self) -> ProviderDescriptor: ...

    @property
    def media(self) -> AIRealtimeMediaPort: ...

    def events(self) -> AsyncIterator[ProviderEvent]: ...

    async def submit_tool_result(self, call_id: str, output: dict[str, Any]) -> bool:
        """Return True if delivered; False if the provider rejected it as stale/duplicate."""
        ...

    async def send_text(self, text: str) -> None: ...

    async def close(self) -> None: ...
