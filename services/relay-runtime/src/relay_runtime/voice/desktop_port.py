"""Desktop media leg for the Gateway ``VoiceBridgeSession``.

Implements kaiwen-gateway's public ``TelephonyMediaPort`` protocol for the local
UI WebSocket (the Gateway's phone endpoints are not assumed for desktop, 02 §2).
The inbound side is a bounded drop-oldest buffer: a slow provider can never make
microphone audio accumulate without limit (03 §5).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from kaiwen_gateway.modules.voice import (
    AudioFormat,
    AudioFrame,
    InterruptionCapabilities,
    MediaPortClosedError,
)

from relay_runtime.contracts.audio_frame import SAMPLE_RATE_HZ, WireAudioFrame

INBOUND_CAPACITY = 25  # 25 x 20 ms = 500 ms upper bound of buffered mic audio


class DesktopMediaPort:
    def __init__(
        self,
        *,
        send_to_ui: Callable[[WireAudioFrame], None],
        clear_ui_output: Callable[[], int],
        capacity: int = INBOUND_CAPACITY,
    ) -> None:
        self._inbound: asyncio.Queue[AudioFrame | None] = asyncio.Queue(maxsize=capacity)
        self._send_to_ui = send_to_ui
        self._clear_ui_output = clear_ui_output
        self._closed = False
        self._out_sequence = 0
        self.inbound_dropped = 0
        self.inbound_accepted = 0
        self.inbound_forwarded = 0  # taken by the Gateway bridge for the provider
        self.outbound_frames = 0

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def interruption_capabilities(self) -> InterruptionCapabilities:
        return InterruptionCapabilities(can_cancel_transport_pending=True)

    def push_inbound(self, frame: WireAudioFrame) -> bool:
        """Non-blocking hand-off from the WS reader. Returns False if dropped."""
        if self._closed or frame.end_of_stream:
            return False
        audio = AudioFrame(
            payload=frame.payload,
            format=AudioFormat.PCM16LE,
            sample_rate=SAMPLE_RATE_HZ,
            channels=1,
            sequence=frame.sequence,
            timestamp_ms=float(frame.timestamp_ms),
            turn_id=None,
        )
        if self._inbound.full():
            self._inbound.get_nowait()  # drop oldest
            self.inbound_dropped += 1
        self._inbound.put_nowait(audio)
        self.inbound_accepted += 1
        return True

    async def receive_frame(self) -> AudioFrame | None:
        if self._closed and self._inbound.empty():
            return None
        frame = await self._inbound.get()
        if frame is not None:
            self.inbound_forwarded += 1
        return frame

    async def send_frame(self, frame: AudioFrame) -> None:
        if self._closed:
            raise MediaPortClosedError("desktop media port closed")
        self._out_sequence += 1
        self.outbound_frames += 1
        self._send_to_ui(
            WireAudioFrame(
                sequence=self._out_sequence,
                turn_id=frame.turn_id or 0,
                timestamp_ms=int(frame.timestamp_ms),
                payload=frame.payload,
            )
        )

    async def clear_pending_output(self) -> None:
        self._clear_ui_output()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        while not self._inbound.empty():
            self._inbound.get_nowait()
        self._inbound.put_nowait(None)
