"""Deterministic scripted provider for tests and labelled development previews.

It is **not** a speech model: it does no ASR and never claims to understand
audio. Inbound audio frames are only counted (proving the Gateway media path);
text commands drive a fixed Turkish script that proposes tool calls, so the real
kaiwen-agent policy/approval pipeline can be exercised end to end without an
API key or paid traffic (PRD gate K1).
"""

from __future__ import annotations

import asyncio
import itertools
import math
import re
import struct
from collections.abc import AsyncIterator
from typing import Any, Final

from kaiwen_gateway.modules.voice import (
    AudioFormat,
    AudioFrame,
    InterruptionCapabilities,
    MediaPortClosedError,
)

from relay_runtime.providers import fake_vehicle
from relay_runtime.providers.base import (
    ProviderCapabilities,
    ProviderDescriptor,
    ProviderEvent,
    ResponseDone,
    ToolCallProposed,
    TranscriptDelta,
    TranscriptFinal,
)

FAKE_PROVIDER_ID: Final[str] = "fake-scripted"
FAKE_MODEL_ID: Final[str] = "fake-scripted-v1"
SAMPLE_RATE: Final[int] = 16_000
FRAME_SAMPLES: Final[int] = 320  # 20 ms @ 16 kHz
ASSISTANT_FRAMES_PER_REPLY: Final[int] = 10

FAKE_DESCRIPTOR: Final[ProviderDescriptor] = ProviderDescriptor(
    provider_id=FAKE_PROVIDER_ID,
    display_name="Fake provider (test)",
    transport="in-process deterministic script",
    models=(FAKE_MODEL_ID,),
    capabilities=ProviderCapabilities(
        audio_in=True,
        audio_out=True,
        tool_calling=True,
        text_input=True,
        transcripts=True,
        interruption=True,
    ),
    verification="test_only",
    requires_api_key=False,
    notes=("Deterministic script; no speech recognition; not a real model.",),
)

_ADD = re.compile(r"^\s*(?:görev\s+ekle|ekle|add)\s*[:\-]?\s+(?P<title>.+?)\s*$", re.IGNORECASE)
_LIST = re.compile(r"^\s*(?:görevleri\s+listele|listele|list)\s*$", re.IGNORECASE)
_UNKNOWN_TOOL = re.compile(r"^\s*(?:komut\s+çalıştır|run)\s*[:\-]?\s+(?P<cmd>.+)$", re.IGNORECASE)


def _tone_frame(index: int, *, amplitude: float = 0.12, freq: float = 220.0) -> bytes:
    """Deterministic low-level sine so the UI 'speaking' state has real amplitude."""
    peak = int(32767 * amplitude)
    start = index * FRAME_SAMPLES
    samples = (
        int(peak * math.sin(2 * math.pi * freq * (start + n) / SAMPLE_RATE))
        for n in range(FRAME_SAMPLES)
    )
    return struct.pack(f"<{FRAME_SAMPLES}h", *samples)


class FakeMediaPort:
    """Bounded, interruptible ``AIRealtimeMediaPort`` for the fake provider."""

    def __init__(self, capacity: int = 64) -> None:
        self._queue: asyncio.Queue[AudioFrame | None] = asyncio.Queue(maxsize=capacity)
        self._closed = False
        self._turn_id = 1
        self._sequence = itertools.count()
        self.frames_received = 0
        self.cancelled_turns: list[int] = []

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def current_turn_id(self) -> int:
        return self._turn_id

    @property
    def interruption_capabilities(self) -> InterruptionCapabilities:
        return InterruptionCapabilities(can_cancel_future_generation=True)

    async def send_frame(self, frame: AudioFrame) -> None:
        if self._closed:
            raise MediaPortClosedError("fake media port closed")
        self.frames_received += 1  # counted only: the fake does no ASR

    async def receive_frame(self) -> AudioFrame | None:
        if self._closed and self._queue.empty():
            return None
        return await self._queue.get()

    async def emit_reply_audio(self, frames: int = ASSISTANT_FRAMES_PER_REPLY) -> None:
        turn = self._turn_id
        for index in range(frames):
            if self._closed or turn != self._turn_id:
                return  # interrupted: stop producing stale audio
            frame = AudioFrame(
                payload=_tone_frame(index),
                format=AudioFormat.PCM16LE,
                sample_rate=SAMPLE_RATE,
                channels=1,
                sequence=next(self._sequence),
                timestamp_ms=float(index * 20),
                turn_id=turn,
            )
            await self._queue.put(frame)

    async def cancel_turn(self, turn_id: int) -> None:
        self.cancelled_turns.append(turn_id)
        self._turn_id = max(self._turn_id, turn_id + 1)
        kept: list[AudioFrame | None] = []
        while not self._queue.empty():
            item = self._queue.get_nowait()
            if item is None or (item.turn_id or 0) > turn_id:
                kept.append(item)
        for item in kept:
            self._queue.put_nowait(item)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        while not self._queue.empty():
            self._queue.get_nowait()
        self._queue.put_nowait(None)


class FakeScriptedProvider:
    def __init__(self) -> None:
        self._media = FakeMediaPort()
        self._events: asyncio.Queue[ProviderEvent | None] = asyncio.Queue(maxsize=64)
        self._calls = itertools.count(1)
        self._pending_calls: dict[str, str] = {}
        self._closed = False
        self.tool_results: list[tuple[str, dict[str, Any]]] = []

    @property
    def descriptor(self) -> ProviderDescriptor:
        return FAKE_DESCRIPTOR

    @property
    def media(self) -> FakeMediaPort:
        return self._media

    async def events(self) -> AsyncIterator[ProviderEvent]:
        while True:
            event = await self._events.get()
            if event is None:
                return
            yield event

    async def _say(self, text: str) -> None:
        await self._events.put(TranscriptDelta("assistant", text, 0))
        await self._events.put(TranscriptFinal("assistant", text))
        await self._media.emit_reply_audio()
        await self._events.put(ResponseDone("completed"))

    async def send_text(self, text: str) -> None:
        if self._closed:
            raise MediaPortClosedError("provider closed")
        await self._events.put(TranscriptFinal("user", text))
        if match := _ADD.match(text):
            await self._propose("tasks.add", {"title": match.group("title")[:200]})
        elif _LIST.match(text):
            await self._propose("tasks.list", {"status": "open"})
        elif match := _UNKNOWN_TOOL.match(text):
            # Simulates a hostile/hallucinated proposal for a tool that is not allowlisted.
            await self._propose("system.shell.run", {"command": match.group("cmd")[:200]})
        elif re.match(r"^\s*araç\s+durumu", text, re.IGNORECASE):
            await self._propose("vehicle.status", {})
        elif isinstance(parsed := fake_vehicle.parse(text), list):
            await self._propose("vehicle.control", {"commands": parsed[:8]})
        elif parsed is not None:
            await self._say(parsed)  # ambiguous: ask, change nothing
        else:
            await self._say("Test sağlayıcısı: bu bir test yanıtıdır.")

    async def _propose(self, name: str, arguments: dict[str, Any]) -> None:
        call_id = f"call-fake-{next(self._calls)}"
        self._pending_calls[call_id] = name
        await self._events.put(ToolCallProposed(call_id, name, arguments))

    async def submit_tool_result(self, call_id: str, output: dict[str, Any]) -> bool:
        name = self._pending_calls.pop(call_id, None)
        if name is None:
            return False  # stale/unknown call ids are ignored, never re-executed
        self.tool_results.append((call_id, output))
        if name.startswith("vehicle.") and output.get("error_code") != "TOOL_INVALID_ARGUMENTS":
            await self._say(fake_vehicle.describe(output))
            return True
        if not output.get("ok"):
            code = output.get("error_code", "")
            if code == "TOOL_DENIED":
                await self._say("İşlem onaylanmadı; hiçbir değişiklik yapılmadı.")
            else:
                await self._say("Bu işlemi yapamıyorum; hiçbir değişiklik yapılmadı.")
            return True
        if name == "tasks.add":
            title = output.get("task", {}).get("title", "")
            await self._say(f"Görev eklendi: {title}")
        elif name == "tasks.list":
            await self._say(f"{output.get('count', 0)} açık görev var.")
        return True

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._media.close()
        while not self._events.empty():
            self._events.get_nowait()
        self._events.put_nowait(None)
