"""Scriptable local mock of the OpenAI Realtime GA WebSocket (loopback only, no key).

Event names/fields follow developers.openai.com/api/reference/resources/realtime.
It is a test double for the *provider*, not for Gateway: the real kaiwen-gateway
``OpenAIRealtimeMediaAdapter`` connects to it over a real WebSocket.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any

import websockets


@dataclass
class ToolScript:
    call_id: str = "call_1"
    name: str = "tasks_add"
    arguments: str = '{"title": "Renault sunumu", "due_at": null}'
    duplicate: bool = False


@dataclass
class MockRealtimeServer:
    tool: ToolScript | None = field(default_factory=ToolScript)
    drop_after_tool: bool = False
    received: list[dict[str, Any]] = field(default_factory=list)
    received_at: list[float] = field(default_factory=list)
    connections: int = 0
    auth_headers: list[str] = field(default_factory=list)
    _server: Any = None
    url: str = ""
    _tool_sent: bool = False
    sockets: list[Any] = field(default_factory=list)
    active_response: str | None = None  # a response still streaming (no response.done yet)

    async def start(self) -> None:
        self._server = await websockets.serve(self._handle, "127.0.0.1", 0)
        port = next(iter(self._server.sockets)).getsockname()[1]
        self.url = f"ws://127.0.0.1:{port}/v1/realtime"

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    def of(self, etype: str) -> list[dict[str, Any]]:
        return [e for e in self.received if e.get("type") == etype]

    async def _send_function_call(self, ws: Any, resp_id: str) -> None:
        assert self.tool is not None
        item = {
            "id": f"item_{self.tool.call_id}",
            "type": "function_call",
            "status": "completed",
            "call_id": self.tool.call_id,
            "name": self.tool.name,
            "arguments": self.tool.arguments,
        }
        events: list[dict[str, Any]] = [
            {"type": "response.created", "response": {"id": resp_id, "status": "in_progress"}},
            {
                "type": "response.function_call_arguments.done",
                "response_id": resp_id,
                "item_id": item["id"],
                "output_index": 0,
                "call_id": self.tool.call_id,
                "name": self.tool.name,
                "arguments": self.tool.arguments,
            },
            {"type": "response.output_item.done", "response_id": resp_id, "item": item},
            {
                "type": "response.done",
                "response": {"id": resp_id, "status": "completed", "output": [item]},
            },
        ]
        for event in events:
            await ws.send(json.dumps(event))

    async def _handle(self, ws: Any) -> None:
        self.connections += 1
        self.sockets.append(ws)
        request = getattr(ws, "request", None)
        headers = dict(getattr(request, "headers", {}) or {})
        self.auth_headers.append(headers.get("Authorization", headers.get("authorization", "")))
        try:
            async for raw in ws:
                event = json.loads(raw)
                self.received.append(event)
                self.received_at.append(time.perf_counter())
                etype = event.get("type")
                if etype == "session.update":
                    await ws.send(
                        json.dumps({"type": "session.updated", "session": event["session"]})
                    )
                elif etype == "input_audio_buffer.append" and self.tool and not self._tool_sent:
                    self._tool_sent = True
                    await self._send_function_call(ws, "resp_tool")
                    if self.tool.duplicate:
                        await self._send_function_call(ws, "resp_tool_dup")
                    if self.drop_after_tool:
                        await asyncio.sleep(0.05)
                        await ws.close(code=1011)
                        return
                elif etype == "response.create":
                    await self._continue(ws)
                elif etype == "response.cancel" and self.active_response:
                    # Like OpenAI: a cancelled in-flight response ends with done(cancelled).
                    rid, self.active_response = self.active_response, None
                    await ws.send(
                        json.dumps(
                            {
                                "type": "response.done",
                                "response": {"id": rid, "status": "cancelled"},
                            }
                        )
                    )
        except websockets.ConnectionClosed:
            return

    async def push_audio_delta(self, response_id: str, samples: int = 960) -> None:
        """Test hook: the provider keeps streaming audio of ``response_id`` (after a barge-in)."""
        payload = json.dumps(
            {
                "type": "response.output_audio.delta",
                "response_id": response_id,
                "delta": base64.b64encode(b"\x10\x00" * samples).decode("ascii"),
            }
        )
        for ws in list(self.sockets):
            try:
                await ws.send(payload)
            except websockets.ConnectionClosed:
                continue  # the client already closed this socket (session ended)

    async def send_event(self, event: dict[str, Any]) -> None:
        """Test hook: push any provider event to every connected socket."""
        payload = json.dumps(event)
        for ws in list(self.sockets):
            try:
                await ws.send(payload)
            except websockets.ConnectionClosed:
                continue

    async def respond(
        self, response_id: str = "resp_n", frames: int = 3, *, done: bool = True
    ) -> None:
        """Test hook: a complete spoken response (audio + transcript + done) on every socket."""
        for ws in list(self.sockets):
            await ws.send(json.dumps({"type": "response.created", "response": {"id": response_id}}))
        for _ in range(frames):
            await self.push_audio_delta(response_id)
        self.active_response = None if done else response_id
        for ws in list(self.sockets if done else []):
            await ws.send(
                json.dumps(
                    {
                        "type": "response.done",
                        "response": {"id": response_id, "status": "completed"},
                    }
                )
            )

    async def _continue(self, ws: Any) -> None:
        resp = "resp_cont"
        await ws.send(json.dumps({"type": "response.created", "response": {"id": resp}}))
        await ws.send(
            json.dumps(
                {
                    "type": "response.output_audio_transcript.delta",
                    "response_id": resp,
                    "item_id": "it",
                    "delta": "Ekledim",
                }
            )
        )
        for _ in range(3):
            await ws.send(
                json.dumps(
                    {
                        "type": "response.output_audio.delta",
                        "response_id": resp,
                        "delta": base64.b64encode(b"\x10\x00" * 960).decode("ascii"),
                    }
                )
            )
        await ws.send(
            json.dumps(
                {
                    "type": "response.output_audio_transcript.done",
                    "response_id": resp,
                    "item_id": "it",
                    "transcript": "Görevi ekledim.",
                }
            )
        )
        await ws.send(
            json.dumps({"type": "response.done", "response": {"id": resp, "status": "completed"}})
        )
