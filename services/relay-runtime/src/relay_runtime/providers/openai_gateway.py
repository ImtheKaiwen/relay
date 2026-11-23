"""OpenAI live voice through kaiwen-gateway 0.1.0b2's *public* adapters.

Verified capability boundary of the pinned Gateway release (source-inspected,
see documents/10_INTEGRATION_CAPABILITY_MATRIX.md):

* ``OpenAIRealtimeMediaAdapter`` / ``OpenAIGPTLiveMediaAdapter`` stream PCM16
  audio in both directions and support turn cancellation.
* Their ``session.update`` carries no ``tools``; ``function_call`` events,
  transcripts and ``conversation.item.create`` (tool output) are neither surfaced
  nor accepted. Therefore **tool calling through Gateway is BLOCKED** until
  Gateway exposes a semantic event/tool side channel as a public API.

Relay does not patch or fork Gateway internals to hide that gap (AGENTS.md).
This provider is therefore audio-only, ``not_verified`` live, and kept behind an
explicit developer flag. It never logs or returns the API key.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any, Final

from kaiwen_gateway.modules.voice import AIRealtimeMediaPort

from relay_runtime.providers.base import (
    ProviderCapabilities,
    ProviderDescriptor,
    ProviderEvent,
)

OPENAI_REALTIME_PROVIDER_ID: Final[str] = "openai-realtime-gateway"
OPENAI_GPT_LIVE_PROVIDER_ID: Final[str] = "openai-gpt-live-gateway"

GATEWAY_TOOL_GAP: Final[str] = (
    "kaiwen-gateway 0.1.0b2 OpenAI adapters do not expose function-call/transcript "
    "events or accept tool results; Gateway->Agent tool bridge is BLOCKED upstream."
)

_AUDIO_ONLY = ProviderCapabilities(
    audio_in=True,
    audio_out=True,
    tool_calling=False,
    text_input=False,
    transcripts=False,
    interruption=True,
)

OPENAI_REALTIME_DESCRIPTOR: Final[ProviderDescriptor] = ProviderDescriptor(
    provider_id=OPENAI_REALTIME_PROVIDER_ID,
    display_name="OpenAI Realtime (Gateway)",
    transport="kaiwen-gateway OpenAIRealtimeMediaAdapter (wss /v1/realtime)",
    models=("gpt-realtime",),
    capabilities=_AUDIO_ONLY,
    verification="not_verified",
    requires_api_key=True,
    blocked_reason=GATEWAY_TOOL_GAP,
)

OPENAI_GPT_LIVE_DESCRIPTOR: Final[ProviderDescriptor] = ProviderDescriptor(
    provider_id=OPENAI_GPT_LIVE_PROVIDER_ID,
    display_name="OpenAI GPT-Live (Gateway)",
    transport="kaiwen-gateway OpenAIGPTLiveMediaAdapter (wss /v1/live/sessions)",
    models=("gpt-live-1",),
    capabilities=_AUDIO_ONLY,
    verification="not_verified",
    requires_api_key=True,
    blocked_reason=GATEWAY_TOOL_GAP,
)


class CapabilityUnsupportedError(RuntimeError):
    pass


class GatewayAudioOnlyProvider:
    """Wraps a Gateway OpenAI media adapter; semantic channel stays empty."""

    def __init__(self, descriptor: ProviderDescriptor, media: AIRealtimeMediaPort) -> None:
        self._descriptor = descriptor
        self._media = media
        self._closed = asyncio.Event()

    @property
    def descriptor(self) -> ProviderDescriptor:
        return self._descriptor

    @property
    def media(self) -> AIRealtimeMediaPort:
        return self._media

    async def events(self) -> AsyncIterator[ProviderEvent]:
        await self._closed.wait()
        return
        yield  # pragma: no cover - makes this an async generator

    async def submit_tool_result(self, call_id: str, output: dict[str, Any]) -> None:
        raise CapabilityUnsupportedError(GATEWAY_TOOL_GAP)

    async def send_text(self, text: str) -> None:
        raise CapabilityUnsupportedError("text input is not exposed by the Gateway adapter")

    async def close(self) -> None:
        self._closed.set()
        await self._media.close()


def build_gateway_provider(
    provider_id: str, *, session_id: str, api_key: str, model: str
) -> GatewayAudioOnlyProvider:
    """Construct the real Gateway adapter (imports the optional transport lazily)."""
    if provider_id == OPENAI_REALTIME_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_realtime import (  # noqa: PLC0415 - optional extra
            OpenAIRealtimeConfig,
            OpenAIRealtimeMediaAdapter,
        )

        realtime = OpenAIRealtimeMediaAdapter(
            call_id=session_id,
            tenant_id="relay-local",
            config=OpenAIRealtimeConfig(api_key=api_key, model=model),
        )
        return GatewayAudioOnlyProvider(OPENAI_REALTIME_DESCRIPTOR, realtime)
    if provider_id == OPENAI_GPT_LIVE_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_gpt_live import (  # noqa: PLC0415 - optional extra
            OpenAIGPTLiveConfig,
            OpenAIGPTLiveMediaAdapter,
        )

        live = OpenAIGPTLiveMediaAdapter(
            call_id=session_id,
            tenant_id="relay-local",
            config=OpenAIGPTLiveConfig(api_key=api_key, model=model),
        )
        return GatewayAudioOnlyProvider(OPENAI_GPT_LIVE_DESCRIPTOR, live)
    raise ValueError("unknown gateway provider")
