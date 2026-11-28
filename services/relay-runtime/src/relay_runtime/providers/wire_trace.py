"""What actually crossed the provider socket: event NAMES, counts and timings - never content.

Gateway adapters accept a ``transport_connector``; Relay wraps Gateway's own default connector,
so there is still one OpenAI client. Nothing here stores audio, transcripts, tool arguments,
provider messages or credentials. Provider error messages are only read in memory to choose a
category (key, permission, quota, timeout ...).
"""

from __future__ import annotations

import array
import base64
import binascii
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Any, Final

_NAME: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9_.:]{1,80}$")
_AUDIO_APPEND: Final[frozenset[str]] = frozenset(
    {"input_audio_buffer.append", "session.input_audio.append"}
)
_AUDIO_OUT: Final[frozenset[str]] = frozenset(
    {"response.output_audio.delta", "session.output_audio.delta"}
)
# Received event name -> pipeline milestone.
_MILESTONES: Final[dict[str, str]] = {
    "session.updated": "ready",
    "session.started": "ready",
    "input_audio_buffer.speech_started": "speech",
    "session.input_transcript.delta": "speech",
    "response.created": "response",
    "response.event:response.created": "response",
    "response.output_audio.delta": "output",
    "session.output_transcript.delta": "output",
}
# A sample above this is sound, not digital silence (about -50 dBFS).
SIGNAL_PEAK: Final[int] = 100


def classify(text: str) -> str:
    """A public error code for a provider/transport message. The message itself is discarded."""
    lowered = text.lower()
    if any(k in lowered for k in ("insufficient_quota", "billing", "exceeded your current quota")):
        return "PROVIDER_QUOTA"
    if any(k in lowered for k in ("invalid_api_key", "incorrect api key", "http 401")):
        return "KEY_INVALID"
    if any(
        k in lowered
        for k in ("model_not_found", "does not have access", "http 403", "permission", "forbidden")
    ):
        return "MODEL_NOT_AUTHORIZED"
    if "rate_limit" in lowered or "http 429" in lowered:
        return "RATE_LIMITED"
    if any(k in lowered for k in ("timed out", "timeout", "session_expired", "maximum duration")):
        return "PROVIDER_TIMEOUT"
    return "PROVIDER_UNAVAILABLE"


def peak_of(payload: bytes) -> int:
    samples = array.array("h")
    samples.frombytes(payload[: len(payload) - len(payload) % 2])
    return max((abs(s) for s in samples), default=0)


class ProviderTrace:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._started = clock()
        self.sent: Counter[str] = Counter()
        self.received: Counter[str] = Counter()
        self.audio_chunks_sent = 0
        self.audio_bytes_sent = 0
        self.audio_peak_sent = 0
        self.audio_chunks_received = 0
        self.errors: list[str] = []
        self.failure: str | None = None
        self.closed_by_provider = False
        # Billing counters as the provider reports them (numbers only).
        self.usage_seconds = 0
        self.input_tokens = 0
        self.cached_tokens = 0
        self.output_tokens = 0
        self.milestones: dict[str, int] = {}
        self.listener: Callable[[str], None] | None = None

    def mark(self, name: str, *, every: bool = False) -> None:
        first = name not in self.milestones
        if first:
            self.milestones[name] = int((self._clock() - self._started) * 1000)
        if (first or every) and self.listener is not None:
            self.listener(name)

    def outgoing(self, payload: dict[str, Any]) -> None:
        kind = _name(payload.get("type"))
        self.sent[kind] += 1
        if kind not in _AUDIO_APPEND:
            return
        audio = payload.get("audio")
        if not isinstance(audio, str):
            return
        try:
            raw = base64.b64decode(audio, validate=True)
        except (binascii.Error, ValueError):
            return
        self.audio_chunks_sent += 1
        self.audio_bytes_sent += len(raw)
        self.audio_peak_sent = max(self.audio_peak_sent, peak_of(raw))

    def incoming(self, event: dict[str, Any]) -> None:
        kind = _name(event.get("type"))
        if kind == "response.event":
            nested = event.get("event")
            if isinstance(nested, dict):
                kind = f"response.event:{_name(nested.get('type'))}"
        self.received[kind] += 1
        self._usage(kind, event)
        if kind in _AUDIO_OUT:
            self.audio_chunks_received += 1
        if kind == "error":
            self._error(event.get("error"))
        elif kind == "response.done":
            response = event.get("response")
            if isinstance(response, dict) and response.get("status") == "failed":
                details = response.get("status_details")
                self._error(details.get("error") if isinstance(details, dict) else None)
        if milestone := _MILESTONES.get(kind):
            self.mark(milestone, every=milestone in {"speech", "response"})

    def _usage(self, kind: str, event: dict[str, Any]) -> None:
        if kind == "session.usage.updated":  # GPT-Live voice time, cumulative
            usage = event.get("usage")
            if isinstance(usage, dict):
                self.usage_seconds = max(self.usage_seconds, _count(usage.get("seconds")))
            return
        if kind == "response.event:response.completed":  # GPT-Live backend model
            nested = event.get("event")
            response = nested.get("response") if isinstance(nested, dict) else None
        elif kind == "response.done":  # Realtime
            response = event.get("response")
        else:
            return
        usage = response.get("usage") if isinstance(response, dict) else None
        if not isinstance(usage, dict):
            return
        self.input_tokens += _count(usage.get("input_tokens"))
        self.output_tokens += _count(usage.get("output_tokens"))
        details = usage.get("input_tokens_details") or usage.get("input_token_details")
        if isinstance(details, dict):
            self.cached_tokens += _count(details.get("cached_tokens"))

    def broke(self, error: BaseException) -> None:
        """Connecting or the socket failed."""
        self.failure = self.failure or classify(f"{type(error).__name__} {error}")
        self.mark("closed")

    def closed(self) -> None:
        self.closed_by_provider = True
        self.mark("closed")

    def _error(self, error: Any) -> None:
        if not isinstance(error, dict):
            self.failure = self.failure or "PROVIDER_UNAVAILABLE"
            return
        code = str(error.get("code") or error.get("type") or "provider_error")
        if len(self.errors) < 8 and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", code):
            self.errors.append(code)
        self.failure = self.failure or classify(f"{code} {error.get('message') or ''}")

    def event_counts(self, counts: Counter[str]) -> str:
        """``name:count,...`` bounded for the diagnostics log."""
        text = ""
        for name, count in sorted(counts.items()):
            part = f"{name}:{count}"
            if len(text) + len(part) + 1 > 600:
                break
            text = f"{text},{part}" if text else part
        return text


def _count(value: Any) -> int:
    return int(value) if isinstance(value, int | float) and 0 <= value < 10**12 else 0


def _name(value: Any) -> str:
    return value if isinstance(value, str) and _NAME.fullmatch(value) else "other"


class _Traced:
    def __init__(self, inner: Any, trace: ProviderTrace) -> None:
        self._inner = inner
        self._trace = trace
        self._closing = False

    async def send_json(self, payload: dict[str, Any]) -> None:
        try:
            await self._inner.send_json(payload)
        except Exception as exc:
            if not self._closing:
                self._trace.broke(exc)
            raise
        self._trace.outgoing(payload)

    async def receive_json(self) -> dict[str, Any] | None:
        try:
            event = await self._inner.receive_json()
        except Exception as exc:
            if not self._closing:
                self._trace.broke(exc)
            raise
        if event is None:
            if not self._closing:
                self._trace.closed()
            return None
        self._trace.incoming(event)
        return event

    async def close(self) -> None:
        self._closing = True  # our own close is not the provider's
        await self._inner.close()


def traced(
    connector: Callable[[Any], Awaitable[Any]], trace: ProviderTrace
) -> Callable[[Any], Awaitable[Any]]:
    async def connect(config: Any) -> Any:
        try:
            transport = await connector(config)
        except Exception as exc:
            trace.broke(exc)
            raise
        trace.mark("connected")
        return _Traced(transport, trace)

    return connect
