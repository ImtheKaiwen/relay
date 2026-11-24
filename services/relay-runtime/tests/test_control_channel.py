"""ControlChannel reader semantics (POSIX: fd reader on the loop; Windows: cancellable thread)."""

from __future__ import annotations

import asyncio
import os
import sys

import pytest

from relay_runtime.ipc.control import MAX_LINE_BYTES, ControlChannel


def _pipe_channel() -> tuple[ControlChannel, int]:
    r, w = os.pipe()
    channel = ControlChannel(stdin=os.fdopen(r, "rb", buffering=0), stdout=open(os.devnull, "wb"))  # noqa: SIM115
    return channel, w


async def test_lines_split_across_writes_and_eof() -> None:
    channel, w = _pipe_channel()
    channel.start(asyncio.get_running_loop())
    try:
        os.write(w, b'{"a":1}\n{"b"')
        assert await asyncio.wait_for(channel.read(), 5) == b'{"a":1}\n'
        os.write(w, b":2}\n")
        assert await asyncio.wait_for(channel.read(), 5) == b'{"b":2}\n'
        os.close(w)
        assert await asyncio.wait_for(channel.read(), 5) is None
    finally:
        assert channel.stop()


async def test_stop_with_pipe_still_open_returns_promptly() -> None:
    channel, w = _pipe_channel()
    channel.start(asyncio.get_running_loop())
    try:
        await asyncio.sleep(0.05)
        assert channel.stop(timeout=2.0) is True  # host never closed the pipe
    finally:
        os.close(w)


async def test_oversized_line_is_surfaced_not_buffered_forever() -> None:
    channel, w = _pipe_channel()
    channel.start(asyncio.get_running_loop())
    try:
        os.write(w, b"x" * (MAX_LINE_BYTES + 50) + b"\n")
        first = await asyncio.wait_for(channel.read(), 5)
        assert first is not None and len(first) > MAX_LINE_BYTES
    finally:
        channel.stop()
        os.close(w)


@pytest.mark.skipif(sys.platform == "win32", reason="fd reader is the POSIX path")
async def test_posix_reader_creates_no_thread() -> None:
    channel, w = _pipe_channel()
    channel.start(asyncio.get_running_loop())
    try:
        assert channel._thread is None
    finally:
        channel.stop()
        os.close(w)
