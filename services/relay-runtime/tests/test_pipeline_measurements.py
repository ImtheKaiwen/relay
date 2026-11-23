"""Loopback latency samples for the Relay → Gateway → mock-OpenAI path (opt-in, -m measure).

What is real: Gateway adapter (resampling, base64, WebSocket client), VoiceBridgeSession,
LiveSession, Agent ToolExecutor + approval gate, SQLite. What is mocked: the OpenAI server
(loopback) and the user (approvals are resolved programmatically). Numbers describe this
machine's loopback overhead only — not network or model latency, and not a benchmark.
"""

from __future__ import annotations

import asyncio
import statistics
import time
from pathlib import Path

import pytest

from tests.mock_openai import MockRealtimeServer, ToolScript
from tests.test_gateway_live_integration import LiveHarness, mic_frame

pytestmark = [pytest.mark.integration, pytest.mark.measure]


def _pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[index]


def _report(name: str, values: list[float]) -> None:
    print(
        f"{name}: n={len(values)} p50={statistics.median(values):.2f} ms "
        f"p95={_pct(values, 0.95):.2f} ms max={max(values):.2f} ms"
    )


async def test_measure_loopback_pipeline(tmp_path: Path) -> None:
    capture_to_gateway: list[float] = []
    approval_to_result: list[float] = []
    interruption: list[float] = []
    for run in range(20):
        server = MockRealtimeServer(tool=ToolScript(call_id=f"call_{run}"))
        await server.start()
        run_dir = tmp_path / f"r{run}"
        run_dir.mkdir()
        h = LiveHarness(run_dir, server)
        await h.session.start()
        try:
            # capture -> Gateway -> provider socket (one 20 ms frame, after connect)
            async with asyncio.timeout(5):
                while not server.of("session.update"):
                    await asyncio.sleep(0.001)
            before = len(server.received)
            pushed = time.perf_counter()
            h.session.push_audio(mic_frame(0))
            async with asyncio.timeout(5):
                while not any(
                    e.get("type") == "input_audio_buffer.append" for e in server.received[before:]
                ):
                    await asyncio.sleep(0.0005)
            idx = next(
                i
                for i in range(before, len(server.received))
                if server.received[i].get("type") == "input_audio_buffer.append"
            )
            capture_to_gateway.append((server.received_at[idx] - pushed) * 1000)

            # Proposal -> approval.requested is not sampled: both are emitted in the same
            # event-loop pass and this harness can only observe them by polling.
            requested = await h.wait_for("approval.requested")

            t_approve = time.perf_counter()
            h.approve(requested)
            async with asyncio.timeout(5):
                while not server.of("conversation.item.create"):
                    await asyncio.sleep(0.0005)
            idx = next(
                i
                for i, e in enumerate(server.received)
                if e.get("type") == "conversation.item.create"
            )
            approval_to_result.append((server.received_at[idx] - t_approve) * 1000)

            t_int = time.perf_counter()
            await h.session.interrupt()
            interruption.append((time.perf_counter() - t_int) * 1000)
        finally:
            await h.session.stop("measure")
            await h.emotion.close()
            h.repo.close()
            await server.close()

    _report("capture->gateway->provider socket (1 frame)", capture_to_gateway)
    _report("approval -> function_call_output at provider", approval_to_result)
    _report("session.interrupt() call", interruption)
    assert len(capture_to_gateway) == 20
