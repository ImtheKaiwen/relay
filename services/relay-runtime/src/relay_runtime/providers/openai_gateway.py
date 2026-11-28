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
    ConversationGuidancePort,
    MalformedToolArgumentsError,
    MediaPortError,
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

from relay_runtime.emotion.tone import GUIDANCE_RESET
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
from relay_runtime.providers.wire_trace import ProviderTrace, traced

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
    "Görev araçları kullanıcının onayına tabidir; araç sonucu başarısızsa veya onay "
    "verilmediyse işlemin yapılmadığını açıkça söyle. "
    "Ekranda bir aracın üç boyutlu benzetimi var (gerçek araç değil). Kapı, ön kapak, far, "
    "sinyal, dörtlü, kamera açısı veya sıfırlama istendiğinde vehicle_control aracını çağır; "
    "bir cümledeki bütün işlemleri tek çağrıda sırayla gönder. Bu modelde olmayabilecek bir "
    "parça istense de çağır ve sonuç 'unsupported' derse açıkça desteklenmediğini söyle. "
    "Sağ ve sol aracın kendi yönleridir, kameraya göre değişmez. 'Kapıyı aç' gibi hangi kapı "
    "olduğu belirsizse kısaca sor. Sonuç yalnız 'kabul edildi' demektir; parça hâlâ hareket "
    "ediyor olabilir: 'açılıyor' de, 'açıldı' deme. Araç sorusu için vehicle_status kullan. "
    "Kullanıcının duygusu hakkında tahmin yürütme."
)

# GPT-Live delegates reasoning and tool choice to a Responses backend (Gateway ADR-0009). The
# voice model only talks; the backend proposes calls; Relay's Agent validates, asks the user
# and executes. These prompts are guidance, not enforcement: a spoken "added" is never treated
# as success, only the SQLite row and the Tasks panel are.
LIVE_VOICE_INSTRUCTIONS: Final[str] = (
    "Sen Relay adlı, Türkçe konuşan bir masaüstü sesli asistansın. Kısa ve net konuş. "
    "Kullanıcı yapılacaklar/görevler listesine bir şey eklemek, görev oluşturmak veya listeyi "
    "görmek istediğinde (düzeltme ve iptaller dahil) bunu arka plana devret; selamlaşma ve "
    "kısa açıklamalar için devretme. Görev ekleme kullanıcının ekrandaki onayını bekler. "
    "Arka plandan doğrulanmış sonuç gelmeden asla 'ekledim' veya 'yapıldı' deme; "
    "beklerken onay beklendiğini söyleyebilirsin. "
    "Ekranda bir aracın üç boyutlu benzetimi var. Kapı, ön kapak, cam, bagaj, far, sinyal, "
    "dörtlü, kamera açısı, sıfırlama istekleri ve aracın durumu hakkındaki soruları da arka "
    "plana devret; onay beklemez. Hangi kapı olduğu belirsizse devretmeden kısaca sor. "
    "Sonuç gelmeden araçta bir şey değiştiğini söyleme. Kullanıcının duygusu hakkında tahmin "
    "yürütme."
)
LIVE_BACKEND_INSTRUCTIONS: Final[str] = (
    "You are the task backend of a live Turkish voice conversation. Transcripts can contain "
    "mistakes and later corrections; use the latest context. Use tasks_add to add one task "
    "(title: the short task name in the user's language, without the request wording) and "
    "tasks_list to read the list. Never claim a task was saved unless the tool output has "
    "ok=true. If ok=false, say it was NOT saved (the user may have declined). Do not retry a "
    "declined or cancelled call. "
    "The screen also shows a 3D vehicle SIMULATION. Use vehicle_control for doors, front lid, "
    "windows, trunk, lamps, indicators, camera view and reset, putting all actions of one "
    "request into one call. Right and left are the car's own sides. Call it even if the car may "
    "lack the part; report refused parts as not supported. A successful result means accepted, "
    "parts may still be moving: say 'açılıyor', never 'açıldı' while current differs from "
    "target. On VEHICLE_BUSY say the on-screen approval must be answered first; on "
    "VEHICLE_TIMEOUT say you do not know whether it changed; do not retry by yourself. "
    "Use vehicle_status for questions about the vehicle. "
    "Answer briefly in Turkish with the facts to say aloud."
)
# Start with the model OpenAI's delegation guide recommends; low effort keeps it fast and cheap.
LIVE_BACKEND_MODEL: Final[str] = "gpt-6-luna"
LIVE_BACKEND_MAX_OUTPUT_TOKENS: Final[int] = 1000
# Cost guard: delegated backend responses per paid session before Relay ends it.
MAX_BACKEND_RESPONSES_PER_SESSION: Final[int] = 12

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
        # Documented and mock-tested through the Gateway; real behaviour not verified.
        emotion_context_insertion=True,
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
    transport="kaiwen-gateway GPT-Live adapter + Responses delegation (wss /v1/live/sessions)",
    models=("gpt-live-1", "gpt-live-1.1"),
    capabilities=ProviderCapabilities(
        audio_in=True,
        audio_out=True,
        tool_calling=True,  # via Responses delegation; not yet live-verified
        text_input=False,
        transcripts=True,
        interruption=True,
        # Documented and mock-tested through the Gateway; real behaviour not verified.
        emotion_context_insertion=True,
    ),
    verification="not_verified",
    requires_api_key=True,
    notes=("mock_verified_only", "delegated_tools", "backend_model_billed_separately"),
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
        max_backend_responses: int | None = None,
        trace: ProviderTrace | None = None,
        continuous_audio: bool = False,
    ) -> None:
        if not isinstance(adapter, SemanticRealtimePort):
            raise TypeError("adapter does not implement SemanticRealtimePort")
        self._descriptor = descriptor
        # What crossed the socket (names and counts only); None for injected test adapters.
        self.trace = trace
        # GPT-Live decides when to listen and speak from the audio stream itself: after
        # session.started it must keep arriving, silence included (live-conversations guide).
        self.continuous_audio = continuous_audio
        self._media = adapter
        self._semantic: SemanticRealtimePort = adapter
        self._tool_names = dict(tool_names or {})
        self._revision = 0
        self._closed = False
        self.malformed_tool_calls = 0
        self._max_backend_responses = max_backend_responses
        self.backend_responses = 0
        self.error_codes: list[str] = []  # sanitized provider codes, for diagnostics

    @property
    def tools_available(self) -> bool:
        """False once the Gateway withdrew tool support (e.g. backend settings rejected)."""
        return self._semantic.semantic_capabilities.tool_calls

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
            limit = self._max_backend_responses
            if event.phase == "started":
                self.backend_responses += 1
                if limit is not None and self.backend_responses > limit:
                    return ProviderFailure(code="BACKEND_BUDGET_EXCEEDED", recoverable=False)
            elif limit is not None and self.backend_responses >= limit:
                # The last allowed response finished: close before another one can start.
                return ProviderFailure(code="BACKEND_BUDGET_REACHED", recoverable=False)
            if event.phase == "completed":
                return ResponseDone(status="completed")
            if event.phase == "cancelled":
                return ResponseDone(status="cancelled")
            if event.phase in {"failed", "incomplete"}:
                return ResponseDone(status="failed")
            return None
        if isinstance(event, ProviderErrorEvent):
            if len(self.error_codes) < 8:
                self.error_codes.append(event.code[:64])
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

    @property
    def supports_guidance(self) -> bool:
        return isinstance(self._media, ConversationGuidancePort)

    async def set_guidance(self, guidance: str | None) -> bool:
        """Apply or withdraw a speaking-style note; False if it cannot be sent now."""
        adapter = self._media
        if not isinstance(adapter, ConversationGuidancePort):
            return False
        try:
            await adapter.set_guidance(guidance, reset_note=GUIDANCE_RESET)
        except (MediaPortError, ValueError) as exc:
            logger.info("speaking-style note not sent: %s", type(exc).__name__)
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
    endpoint_url: str | None = None,  # loopback mock in tests; None = the official endpoint
) -> GatewaySemanticProvider:
    """Construct the real Gateway adapter (no network I/O until media starts)."""
    if provider_id == OPENAI_REALTIME_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_realtime import (  # noqa: PLC0415 - optional transport
            DEFAULT_OPENAI_REALTIME_URL,
            OpenAIRealtimeConfig,
            OpenAIRealtimeMediaAdapter,
            connect_openai_realtime_websocket,
        )

        declarations, reverse = build_tool_declarations(tool_schemas)
        trace = ProviderTrace()
        realtime = OpenAIRealtimeMediaAdapter(
            call_id=session_id,
            tenant_id=LOCAL_TENANT,
            transport_connector=traced(connect_openai_realtime_websocket, trace),
            config=OpenAIRealtimeConfig(
                endpoint_url=endpoint_url or DEFAULT_OPENAI_REALTIME_URL,
                api_key=api_key,
                model=model,
                instructions=ASSISTANT_INSTRUCTIONS,
                enable_semantic_events=True,
                tools=declarations,
            ),
        )
        return GatewaySemanticProvider(
            OPENAI_REALTIME_DESCRIPTOR, realtime, tool_names=reverse, trace=trace
        )
    if provider_id == OPENAI_GPT_LIVE_PROVIDER_ID:
        from kaiwen_gateway.adapters.openai_gpt_live import (  # noqa: PLC0415 - optional transport
            DEFAULT_OPENAI_GPT_LIVE_URL,
            OpenAIGPTLiveConfig,
            OpenAIGPTLiveMediaAdapter,
            ResponsesDelegationConfig,
            connect_openai_gpt_live_websocket,
        )

        declarations, reverse = build_tool_declarations(tool_schemas)
        trace = ProviderTrace()
        live = OpenAIGPTLiveMediaAdapter(
            call_id=session_id,
            tenant_id=LOCAL_TENANT,
            transport_connector=traced(connect_openai_gpt_live_websocket, trace),
            config=OpenAIGPTLiveConfig(
                endpoint_url=endpoint_url or DEFAULT_OPENAI_GPT_LIVE_URL,
                api_key=api_key,
                model=model,
                instructions=LIVE_VOICE_INSTRUCTIONS,
                enable_semantic_events=True,
                responses_delegation=ResponsesDelegationConfig(
                    model=LIVE_BACKEND_MODEL,
                    tools=declarations,
                    instructions=LIVE_BACKEND_INSTRUCTIONS,
                    reasoning_effort="low",
                    max_output_tokens=LIVE_BACKEND_MAX_OUTPUT_TOKENS,
                    parallel_tool_calls=False,
                ),
            ),
        )
        return GatewaySemanticProvider(
            OPENAI_GPT_LIVE_DESCRIPTOR,
            live,
            tool_names=reverse,
            max_backend_responses=MAX_BACKEND_RESPONSES_PER_SESSION,
            trace=trace,
            continuous_audio=True,
        )
    raise ValueError("unknown gateway provider")
