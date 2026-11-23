"""Private Rust<->Python control channel: ``relay-control/1`` over the child's stdio.

stdin/stdout are anonymous pipes inherited only by this child, so secrets
(session token, API key) never appear in argv, environment, files or logs
(04 §3-4). stdout carries protocol lines only; logs go to stderr.

Rust -> runtime (one JSON object per line)::

    {"type":"bootstrap","protocol":"relay-control/1","ws_token":"<hex>",
     "data_dir":"...","allowed_origins":["http://tauri.localhost"],
     "allow_unverified_live":false,"emotion_dev_preview":false}
    {"type":"health","id":1}
    {"type":"credential.set","id":2,"provider":"openai","secret":"..."}
    {"type":"credential.clear","id":3}
    {"type":"shutdown","id":4}

runtime -> Rust::

    {"type":"ready","protocol":"relay-control/1","port":51234,"pid":123,"runtime_version":"..."}
    {"type":"health.result","id":1,"health":{...}}
    {"type":"ack","id":2,"ok":true,"error":null}
    {"type":"fatal","code":"BOOTSTRAP_INVALID"}

stdin EOF means the host died: the runtime shuts down (no orphan sidecar).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from collections.abc import Callable
from typing import IO, Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from relay_runtime import CONTROL_PROTOCOL

MAX_LINE_BYTES: Final[int] = 16 * 1024
BOOTSTRAP_TIMEOUT_S: Final[float] = 10.0


class Bootstrap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["bootstrap"]
    protocol: Literal["relay-control/1"]
    ws_token: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    data_dir: Annotated[str, Field(min_length=1, max_length=1024)]
    allowed_origins: Annotated[list[str], Field(min_length=1, max_length=8)]
    allow_unverified_live: bool = False
    emotion_dev_preview: bool = False


class ControlCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["health", "credential.set", "credential.clear", "shutdown"]
    id: Annotated[int, Field(ge=0)]
    provider: Literal["openai"] | None = None
    secret: Annotated[str, Field(min_length=20, max_length=512)] | None = Field(
        default=None, repr=False
    )


class ControlChannel:
    """Line-oriented stdio reader thread + locked stdout writer."""

    def __init__(self, stdin: IO[bytes] | None = None, stdout: IO[bytes] | None = None) -> None:
        self._stdin = stdin or sys.stdin.buffer
        self._stdout = stdout or sys.stdout.buffer
        self._lock = threading.Lock()
        self._queue: asyncio.Queue[bytes | None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._queue = asyncio.Queue(maxsize=64)
        threading.Thread(target=self._read_loop, name="relay-control-reader", daemon=True).start()

    def _read_loop(self) -> None:
        assert self._loop is not None and self._queue is not None
        queue = self._queue
        while True:
            line = self._stdin.readline(MAX_LINE_BYTES + 1)
            if not line:
                self._loop.call_soon_threadsafe(queue.put_nowait, None)
                return
            self._loop.call_soon_threadsafe(queue.put_nowait, line)

    async def read(self) -> bytes | None:
        assert self._queue is not None
        return await self._queue.get()

    def write(self, message: dict[str, Any]) -> None:
        data = (json.dumps(message, separators=(",", ":")) + "\n").encode()
        with self._lock:
            self._stdout.write(data)
            self._stdout.flush()


def parse_bootstrap(line: bytes) -> Bootstrap:
    if len(line) > MAX_LINE_BYTES:
        raise ValueError("bootstrap line too long")
    return Bootstrap.model_validate_json(line)


def parse_command(line: bytes) -> ControlCommand:
    if len(line) > MAX_LINE_BYTES:
        raise ValueError("control line too long")
    return ControlCommand.model_validate_json(line)


def ready_message(port: int, runtime_version: str) -> dict[str, Any]:
    return {
        "type": "ready",
        "protocol": CONTROL_PROTOCOL,
        "port": port,
        "pid": os.getpid(),
        "runtime_version": runtime_version,
    }


ControlHandler = Callable[[ControlCommand], Any]

__all__ = [
    "BOOTSTRAP_TIMEOUT_S",
    "Bootstrap",
    "ControlChannel",
    "ControlCommand",
    "ValidationError",
    "parse_bootstrap",
    "parse_command",
    "ready_message",
]
