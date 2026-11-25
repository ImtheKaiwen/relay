"""OpenAI live voice through kaiwen-gateway's public adapters + semantic side channel.

Gateway (pinned commit, ADR-0008) carries both planes for one upstream session:

* media: ``AIRealtimeMediaPort`` driven by ``VoiceBridgeSession`` (audio only);
* semantics: ``SemanticRealtimePort`` — tool-call proposals, transcripts, response
  lifecycle — mapped here to Relay's canonical ``ProviderEvent`` objects.

Gateway never authorizes a tool call and neither does this module: proposals go to
kaiwen-agent's ``ToolExecutor`` (policy, approval, idempotency) via ``LiveSession``.
This provider never logs, returns or persists the API key.

Verification: mock-verified only (no paid OpenAI traffic in WP-02). Descriptors are
therefore ``not_verified`` and every live session needs explicit user consent with a
duration limit (see ``providers/catalog.py``).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Iterable
from typing import Any, Final

from kaiwen_gateway.modules.voice import (
    AIRealtimeMediaPort,
    MalformedToolArgumentsError,
    ProviderErrorEvent,
    ResponseLifecycleEvent,
    SemanticBackpressureError,
    SemanticChannelError,
    SemanticRealtimePort,
    SessionLifecycleEvent,
    ToolCallRequested,
    ToolDeclaration,
    ToolResult,
    TranscriptEvent,
    parse_tool_arguments,
)
from kaiwen_gateway.modules.voice import (
    ToolCallCancelled as GatewayToolCallCancelled,
)

from relay_runtime.providers.base import (
    ProviderCapabilities,
    ProviderDescriptor,
    ProviderEvent,
    ProviderFailure,
    ResponseDone,
    ToolCallCancelled,
    ToolCallProposed,
    TranscriptDelta,
    TranscriptFinal,
)
from relay_runtime.providers.pricing import GPT_LIVE_PRICING, GPT_REALTIME_PRICING

logger = logging.getLogger(__name__)

OPENAI_REALTIME_PROVIDER_ID: Final[str] = "openai-realtime-gateway"
OPENAI_GPT_LIVE_PROVIDER_ID: Final[str] = "openai-gpt-live-gateway"
LOCAL_TENANT: Final[str] = "relay-local"

ASSISTANT_INSTRUCTIONS: Final[str] = (
    "Sen Relay adlı, Türkçe konuşan bir masaüstü sesli asistansın. Kısa ve net yanıt ver. "
    "Kullanıcı yapılacaklar/görevler listesine bir şey eklemek, not etmek veya hatırlatmak "
    "istediğinde (ör. 'X'i yapılacaklara ekle', 'X görevi oluştur') tasks_add aracını çağır; "
    "title alanına yalnızca görevin kısa adını yaz, istek kalıbını değil. Listeyi görmek "
    "istediğinde tasks_list aracını çağır. Araca ihtiyaç olan bir isteği asla yalnızca sözle "
    "yapılmış gibi yanıtlama. Görev eklemek veya listelemek için yalnızca sana verilen "
    "araçları kullan. "
    "Araç çağrıları kullanıcının onayına tabidir; araç sonucu başarısızsa veya onay "
    "verilmediyse işlemin yapılmadığını açıkça söyle. Kullanıcının duygusu hakkında "
    "tahmin yürütme."
)

# GPT-Live is declared without tools (no verified client-delegation contract, ADR-0008). Telling
# it the truth keeps it from announcing a to-do it cannot create; this is an instruction, not a
# guarantee, so the UI also shows a permanent warning for tool-less sessions.
ASSISTANT_INSTRUCTIONS_NO_TOOLS: Final[str] = (
    "Sen Relay adlı, Türkçe konuşan bir masaüstü sesli asistansın. Kısa ve net yanıt ver. "
    "Bu oturumda görev ekleme, listeleme veya başka hiçbir araç/eylem yeteneğin YOK. "
    "Kullanıcı görev eklemeni veya bir işlem yapmanı isterse bunu yapamadığını açıkça söyle "
    "ve bu işlem için gpt-realtime modelinin seçilmesi gerektiğini belirt. Hiçbir zaman "
    "'eklendi' veya 'yaptım' deme. Kullanıcının duygusu hakkında tahmin yürütme."
)

OPENAI_REALTIME_DESCRIPTOR: Final[ProviderDescriptor] = ProviderDescriptor(
    provider_id=OPENAI_REALTIME_PROVIDER_ID,
    display_name="OpenAI Realtime (Gateway)",
    transport="kaiwen-gateway OpenAIRealtimeMediaAdapter + semantic channel (wss /v1/realtime)",
    models=("gpt-realtime",),
    capabilities=ProviderCapabilities(
        audio_in=True,
        audio_out=True,
        tool_calling=True,
        text_input=False,
        transcripts=True,  # assistant output transcripts; input transcription is off (cost)
        interruption=True,
    ),
    verification="not_verified",
    requires_api_key=True,
    notes=("mock_verified_only", "model_marked_deprecated_by_provider"),
    pricing=(GPT_REALTIME_PRICING,),
    live=True,
)

OPENAI_GPT_LIVE_DESCRIPTOR: Final[ProviderDescriptor] = ProviderDescriptor(
    provider_id=OPENAI_GPT_LIVE_PROVIDER_ID,
    display_name="OpenAI GPT-Live (Gateway)",
    transport="kaiwen-gateway OpenAIGPTLiveMediaAdapter + semantic channel (wss /v1/live/sessions)",
    models=("gpt-live-1", "gpt-live-1.1"),
    capabilities=ProviderCapabilities(
        audio_in=True,
        audio_out=True,
        tool_calling=False,  # no verified client-delegation tool contract (ADR-0008)
        text_input=False,
        transcripts=True,
        interruption=True,
    ),
    verification="not_verified",
    requires_api_key=True,
    notes=("mock_verified_only", "tools_unsupported"),
    pricing=tuple(GPT_LIVE_PRICING.values()),
    live=True,
)


class CapabilityUnsupportedError(RuntimeError):
    pass


def provider_tool_name(relay_name: str) -> str:
    """Relay tool ids use dots (``tasks.add``); provider function names may not."""
    return relay_name.replace(".", "_")


def build_tool_declarations(
    schemas: Iterable[dict[str, Any]],
) -> tuple[tuple[ToolDeclaration, ...], dict[str, str]]:
    """Return Gateway declarations plus a provider-name -> Relay-name reverse map."""
    declarations: list[ToolDeclaration] = []
    reverse: dict[str, str] = {}
    for schema in schemas:
        relay_name = str(schema["name"])
        name = provider_tool_name(relay_name)
        if name in reverse:
            raise ValueError("tool names collide after provider mapping")
        reverse[name] = relay_name
        declarations.append(
            ToolDeclaration(
                name=name,
                description=str(schema.get("description") or relay_name)[:1024],
                parameters=dict(schema["parameters"]),
            )
        )
    return tuple(declarations), reverse


class GatewaySemanticProvider:
    """Relay provider port over a Gateway adapter exposing ``SemanticRealtimePort``."""

    def __init__(
        self,
        descriptor: ProviderDescriptor,
        adapter: AIRealtimeMediaPort,
        *,
        tool_names: dict[str, str] | None = None,
    ) -> None:
        if not isinstance(adapter, SemanticRealtimePort):
            raise TypeError("adapter does not implement SemanticRealtimePort")
        self._descriptor = descriptor
        self._media = adapter
        self._semantic: SemanticRealtimePort = adapter
        self._tool_names = dict(tool_names or {})
        self._revision = 0
        self._closed = False
        self.malformed_tool_calls = 0

    @property
    def descriptor(self) -> ProviderDescriptor:
        return self._descriptor

    @property
    def media(self) -> AIRealtimeMediaPort:
        return self._media

    async def events(self) -> AsyncIterator[ProviderEvent]:
        while True:
            try:
                event = await self._semantic.receive_semantic_event()
            except SemanticBackpressureError:
                yield ProviderFailure(code="SEMANTIC_BACKPRESSURE", recoverable=False)
                return
            if event is None:
                return
            mapped = await self._map(event)
            if mapped is not None:
                yield mapped
            if isinstance(event, SessionLifecycleEvent) and event.phase == "closed":
                return

    async def _map(self, event: object) -> ProviderEvent | None:
        if isinstance(event, ToolCallRequested):
            try:
                arguments = parse_tool_arguments(event)
            except MalformedToolArgumentsError:
                # Never executed; the model gets a structured refusal in the same turn.
                self.malformed_tool_calls += 1
                await self.submit_tool_result(
                    event.call_id, {"ok": False, "error_code": "TOOL_INVALID_ARGUMENTS"}
                )
                return None
            relay_name = self._tool_names.get(event.name, event.name)
            return ToolCallProposed(call_id=event.call_id, name=relay_name, arguments=arguments)
        if isinstance(event, GatewayToolCallCancelled):
            return ToolCallCancelled(call_id=event.call_id, reason=event.reason)
        if isinstance(event, TranscriptEvent):
            if event.is_final:
                return TranscriptFinal(speaker=event.role, text=event.text)
            self._revision += 1
            return TranscriptDelta(
                speaker=event.role, text_delta=event.text, revision=self._revision
            )
        if isinstance(event, ResponseLifecycleEvent):
            if event.phase == "completed":
                return ResponseDone(status="completed")
            if event.phase == "cancelled":
                return ResponseDone(status="cancelled")
            if event.phase in {"failed", "incomplete"}:
                return ResponseDone(status="failed")
            return None
        if isinstance(event, ProviderErrorEvent):
            return ProviderFailure(code=event.code[:64], recoverable=not event.fatal)
        return None

    async def submit_tool_result(self, call_id: str, output: dict[str, Any]) -> bool:
        if not self._semantic.semantic_capabilities.tool_result_continuation:
            raise CapabilityUnsupportedError("provider does not accept tool results")
        try:
            await self._semantic.submit_tool_result(
                ToolResult(call_id=call_id, output=json.dumps(output, ensure_ascii=False))
            )
        except SemanticChannelError as exc:
            # Stale (interrupted/closed), duplicate or unknown: nothing was sent upstream.
            logger.info("tool result not delivered: %s", type(exc).__name__)
            return False
        return True

    async def send_text(self, text: str) -> None:
        raise CapabilityUnsupportedError("text input is not exposed by the Gateway adapter")

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._media.close()


def build_gateway_provider(
    provider_id: str,
    *,
    session_id: str,
    api_key: str,
    model: str,
    tool_schemas: Iterable[dict[str, Any]] = (),
) -> GatewaySemanticProvider:
    """Construct the real Gateway adapter (no network I/O until media starts)."""
    if provider_id == OPENAI_REALTIME_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_realtime import (  # noqa: PLC0415 - optional transport
            OpenAIRealtimeConfig,
            OpenAIRealtimeMediaAdapter,
        )

        declarations, reverse = build_tool_declarations(tool_schemas)
        realtime = OpenAIRealtimeMediaAdapter(
            call_id=session_id,
            tenant_id=LOCAL_TENANT,
            config=OpenAIRealtimeConfig(
                api_key=api_key,
                model=model,
                instructions=ASSISTANT_INSTRUCTIONS,
                enable_semantic_events=True,
                tools=declarations,
            ),
        )
        return GatewaySemanticProvider(OPENAI_REALTIME_DESCRIPTOR, realtime, tool_names=reverse)
    if provider_id == OPENAI_GPT_LIVE_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_gpt_live import (  # noqa: PLC0415 - optional transport
            OpenAIGPTLiveConfig,
            OpenAIGPTLiveMediaAdapter,
        )

        live = OpenAIGPTLiveMediaAdapter(
            call_id=session_id,
            tenant_id=LOCAL_TENANT,
            config=OpenAIGPTLiveConfig(
                api_key=api_key,
                model=model,
                instructions=ASSISTANT_INSTRUCTIONS_NO_TOOLS,
                enable_semantic_events=True,
            ),
        )
        return GatewaySemanticProvider(OPENAI_GPT_LIVE_DESCRIPTOR, live)
    raise ValueError("unknown gateway provider")
