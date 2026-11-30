"""Authenticated loopback WebSocket for the desktop UI (03 §2, 04 §4).

Security properties (each has a negative test in tests/test_ws_server.py):

* binds ``127.0.0.1`` only, ephemeral port; never ``0.0.0.0``;
* the HTTP upgrade is rejected unless ``Origin`` is allowlisted;
* the first frame must be ``auth`` with the per-run token (constant-time compare)
  within ``AUTH_TIMEOUT_S``; nothing else is processed before that;
* the token is never accepted from the URL/query and never logged;
* frame size, JSON size, command rate and audio rate are bounded;
* outbound JSON/audio queues are bounded (audio: drop-oldest; JSON overflow
  closes the connection rather than silently dropping approval events).
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any, Final, Protocol

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from relay_runtime.contracts.audio_frame import AudioFrameError, WireAudioFrame, decode_frame
from relay_runtime.contracts.envelope import (
    CommandEnvelope,
    ContractError,
    ErrorCode,
    EventEnvelope,
    EventSequencer,
    EventType,
    error_payload,
    parse_command,
)

logger = logging.getLogger(__name__)

LOOPBACK_HOST: Final[str] = "127.0.0.1"
AUTH_TIMEOUT_S: Final[float] = 5.0
MAX_FRAME_BYTES: Final[int] = 64 * 1024
JSON_QUEUE_CAPACITY: Final[int] = 256
AUDIO_QUEUE_CAPACITY: Final[int] = 50  # 1 s of 20 ms frames
DEFAULT_ALLOWED_ORIGINS: Final[frozenset[str]] = frozenset(
    {
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    }
)
CLOSE_AUTH_FAILED: Final[int] = 4401
CLOSE_REPLACED: Final[int] = 4409
CLOSE_OVERLOADED: Final[int] = 4413


class TokenBucket:
    def __init__(self, rate_per_s: float, burst: float) -> None:
        self._rate = rate_per_s
        self._burst = burst
        self._tokens = burst
        self._updated = time.monotonic()

    def allow(self) -> bool:
        now = time.monotonic()
        self._tokens = min(self._burst, self._tokens + (now - self._updated) * self._rate)
        self._updated = now
        if self._tokens >= 1:
            self._tokens -= 1
            return True
        return False


@dataclass(slots=True)
class UiConnection:
    """Outbound side of one authenticated UI connection."""

    connection_id: str
    ws: ServerConnection
    sequencer: EventSequencer = field(default_factory=EventSequencer)
    json_queue: asyncio.Queue[str] = field(
        default_factory=lambda: asyncio.Queue(maxsize=JSON_QUEUE_CAPACITY)
    )
    audio_queue: deque[bytes] = field(default_factory=lambda: deque(maxlen=AUDIO_QUEUE_CAPACITY))
    audio_ready: asyncio.Event = field(default_factory=asyncio.Event)
    closed: bool = False
    audio_dropped: int = 0

    def send_event(
        self,
        event_type: EventType,
        payload: dict[str, Any],
        *,
        session_id: str | None = None,
        turn_id: int | None = None,
    ) -> EventEnvelope | None:
        if self.closed:
            return None
        envelope = self.sequencer.make(event_type, payload, session_id=session_id, turn_id=turn_id)
        try:
            self.json_queue.put_nowait(envelope.model_dump_json())
        except asyncio.QueueFull:
            logger.warning("UI event queue overflow; closing connection (fail closed)")
            self.closed = True
            asyncio.get_running_loop().create_task(self.ws.close(CLOSE_OVERLOADED, "overloaded"))
            return None
        return envelope

    def send_audio(self, frame: WireAudioFrame) -> None:
        if self.closed:
            return
        if len(self.audio_queue) == self.audio_queue.maxlen:
            self.audio_dropped += 1
        self.audio_queue.append(frame.encode())
        self.audio_ready.set()

    def clear_audio(self) -> int:
        dropped = len(self.audio_queue)
        self.audio_queue.clear()
        return dropped


class CommandHandler(Protocol):
    async def on_connected(self, connection: UiConnection) -> None: ...

    async def on_disconnected(self, connection: UiConnection) -> None: ...

    async def on_command(
        self, connection: UiConnection, envelope: CommandEnvelope, payload: Any
    ) -> None: ...

    def on_audio(self, connection: UiConnection, frame: WireAudioFrame) -> None: ...


class RuntimeWsServer:
    def __init__(
        self,
        *,
        token: str,
        handler: CommandHandler,
        allowed_origins: frozenset[str] = DEFAULT_ALLOWED_ORIGINS,
        command_rate: tuple[float, float] = (30.0, 60.0),
        audio_rate: tuple[float, float] = (100.0, 200.0),
    ) -> None:
        if len(token) < 32:
            raise ValueError("session token too short")
        self._token = token.encode()
        self._handler = handler
        self._origins = allowed_origins
        self._command_rate = command_rate
        self._audio_rate = audio_rate
        self._server: Server | None = None
        self._active: UiConnection | None = None
        self._counter = 0
        self.auth_failures = 0
        self.origin_rejections = 0

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("server not started")
        sockets = list(self._server.sockets)
        return int(sockets[0].getsockname()[1])

    async def start(self, port: int = 0) -> int:
        self._server = await serve(
            self._handle,
            LOOPBACK_HOST,
            port,
            process_request=self._check_origin,
            max_size=MAX_FRAME_BYTES,
            max_queue=16,
            ping_interval=20,
            ping_timeout=20,
            compression=None,
        )
        return self.port

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def _check_origin(self, connection: ServerConnection, request: Request) -> Response | None:
        origin = request.headers.get("Origin")
        if origin is None or origin not in self._origins:
            self.origin_rejections += 1
            return connection.respond(HTTPStatus.FORBIDDEN, "origin not allowed\n")
        if "?" in request.path:
            # Tokens/parameters in the URL are refused outright (04 §4).
            return connection.respond(HTTPStatus.BAD_REQUEST, "query not allowed\n")
        return None

    async def _authenticate(self, ws: ServerConnection) -> bool:
        try:
            raw = await asyncio.wait_for(ws.recv(), AUTH_TIMEOUT_S)
        except (TimeoutError, ConnectionClosed):
            return False
        if not isinstance(raw, str):
            return False
        try:
            envelope, payload = parse_command(raw)
        except ContractError:
            return False
        if envelope.type != "auth":
            return False
        token = getattr(payload, "token", "")
        return hmac.compare_digest(token.encode(), self._token)

    async def _handle(self, ws: ServerConnection) -> None:
        if not await self._authenticate(ws):
            self.auth_failures += 1
            with contextlib.suppress(ConnectionClosed):
                await ws.close(CLOSE_AUTH_FAILED, "authentication failed")
            return
        self._counter += 1
        connection = UiConnection(connection_id=f"conn-{self._counter}", ws=ws)
        previous, self._active = self._active, connection
        if previous is not None:
            await close_replaced(previous)
        try:
            await serve_connection(
                connection,
                self._handler,
                command_rate=self._command_rate,
                audio_rate=self._audio_rate,
            )
        finally:
            if self._active is connection:
                self._active = None


async def close_replaced(previous: UiConnection) -> None:
    previous.closed = True
    with contextlib.suppress(Exception):
        await previous.ws.close(CLOSE_REPLACED, "replaced by newer connection")


async def serve_connection(
    connection: UiConnection,
    handler: CommandHandler,
    *,
    command_rate: tuple[float, float] = (30.0, 60.0),
    audio_rate: tuple[float, float] = (100.0, 200.0),
    on_activity: Callable[[], None] | None = None,
) -> None:
    """Run one already-authenticated connection until it closes (shared by both servers)."""
    writer = asyncio.create_task(_writer(connection), name="relay-ws-writer")
    try:
        connection.send_event(
            "auth.ok",
            {"connection_id": connection.connection_id, "protocol_version": "1.0"},
        )
        await handler.on_connected(connection)
        await _reader(connection, handler, command_rate, audio_rate, on_activity)
    finally:
        connection.closed = True
        writer.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await writer
        await handler.on_disconnected(connection)


async def _reader(
    connection: UiConnection,
    handler: CommandHandler,
    command_rate: tuple[float, float],
    audio_rate: tuple[float, float],
    on_activity: Callable[[], None] | None,
) -> None:
    commands = TokenBucket(*command_rate)
    audio = TokenBucket(*audio_rate)
    try:
        async for message in connection.ws:
            if connection.closed:
                return
            if on_activity is not None:
                on_activity()
            if isinstance(message, bytes):
                if not audio.allow():
                    continue  # audio flood: drop silently, bounded
                try:
                    frame = decode_frame(message)
                except AudioFrameError:
                    connection.send_event(
                        "error.public", error_payload(ErrorCode.AUDIO_FORMAT_UNSUPPORTED)
                    )
                    continue
                handler.on_audio(connection, frame)
                continue
            if not commands.allow():
                connection.send_event("error.public", error_payload(ErrorCode.RATE_LIMITED))
                continue
            await _dispatch(connection, handler, message)
    except ConnectionClosed:
        return


async def _dispatch(connection: UiConnection, handler: CommandHandler, message: str) -> None:
    try:
        envelope, payload = parse_command(message)
    except ContractError as error:
        request_id = _best_effort_request_id(message)
        connection.send_event(
            "command.result",
            {"request_id": request_id, "ok": False, "error_code": error.code.value},
        )
        return
    if envelope.type == "auth":
        connection.send_event(
            "command.result",
            {"request_id": envelope.request_id, "ok": True, "error_code": None},
        )
        return
    try:
        await handler.on_command(connection, envelope, payload)
    except Exception:
        logger.exception("command handler failed")
        connection.send_event(
            "command.result",
            {
                "request_id": envelope.request_id,
                "ok": False,
                "error_code": ErrorCode.INTERNAL.value,
            },
        )


async def _writer(connection: UiConnection) -> None:
    async def pump_json() -> None:
        while True:
            text = await connection.json_queue.get()
            await connection.ws.send(text)

    async def pump_audio() -> None:
        while True:
            await connection.audio_ready.wait()
            while connection.audio_queue:
                await connection.ws.send(connection.audio_queue.popleft())
            connection.audio_ready.clear()

    tasks = [asyncio.create_task(pump_json()), asyncio.create_task(pump_audio())]
    try:
        await asyncio.gather(*tasks)
    except (ConnectionClosed, asyncio.CancelledError):
        pass
    finally:
        for task in tasks:
            task.cancel()


def _best_effort_request_id(message: str) -> str | None:
    try:
        data = json.loads(message)
    except ValueError:
        return None
    if isinstance(data, dict):
        value = data.get("request_id")
        if isinstance(value, str) and len(value) <= 128:
            return value
    return None


AsyncCallback = Callable[[], Awaitable[None]]
