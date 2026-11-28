"""vehicle.control through both OpenAI paths: real Gateway adapters, MOCKED OpenAI servers.

Proves the declaration, the function call, the UI exchange and that the real tool result goes
back to the model on each protocol, without a key or cost. It does NOT prove which call a real
model makes for a Turkish sentence or what it says afterwards: that is NOT_VERIFIED.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.vehicle.bridge import VehicleBridge
from tests.mock_openai import MockRealtimeServer, ToolScript
from tests.test_gateway_live_integration import SESSION as REALTIME_SESSION
from tests.test_gateway_live_integration import LiveHarness, _wait_server
from tests.test_wp044_gpt_live_delegation import SESSION as LIVE_SESSION
from tests.test_wp044_gpt_live_delegation import Harness, MockLive, until

pytestmark = pytest.mark.integration

ARGUMENTS = json.dumps(
    {
        "commands": [
            {"type": "set_opening", "target": "door.all", "percent": 100},
            {"type": "set_opening", "target": "trunk", "percent": 100},
        ]
    }
)
STATE = {
    "ready": True,
    "visible": True,
    "driver_side": "left",
    "openings": {"door.front_left": {"current": 0, "target": 100}},
    "lights": {},
    "view": "overview",
}
ANSWERS = [
    {"ok": True, "changed": True, "targets": ["door.front_left"]},
    {"ok": False, "error": "unsupported", "target": "trunk"},
]


class AnsweringUi:
    """Stands for the UI: answers each published request on the next loop turn."""

    def __init__(self, session_id: str) -> None:
        self.requests: list[dict[str, Any]] = []
        self.bridge = VehicleBridge(self.publish, approval_pending=lambda _s: False)
        self.session_id = session_id

    def publish(self, session_id: str, turn_id: int, payload: dict[str, Any]) -> bool:
        self.requests.append(payload)
        answer = {"results": ANSWERS, "state": STATE}
        asyncio.get_running_loop().call_soon(
            self.bridge.resolve, session_id, payload["vehicle_request_id"], answer
        )
        return True


def _check_output(output: dict[str, Any]) -> None:
    assert output["ok"] is False and output["accepted"] == 1 and output["refused"] == 1
    assert output["error_code"] == "VEHICLE_UNSUPPORTED"
    assert output["results"][1]["command"]["target"] == "trunk"
    assert "still moving" in output["note"]


async def test_realtime_calls_the_vehicle_and_receives_the_real_result(tmp_path: Path) -> None:
    server = MockRealtimeServer(tool=ToolScript(name="vehicle_control", arguments=ARGUMENTS))
    await server.start()
    ui = AnsweringUi(REALTIME_SESSION)
    h = LiveHarness(tmp_path, server, vehicle=ui.bridge)
    await h.session.start()
    try:
        await h.speak()
        completed = await h.wait_for("tool.completed")
        assert completed["tool_name"] == "vehicle.control"
        assert completed["outcome"] == "succeeded"
        await _wait_server(server, "response.create")
        names = [t["name"] for t in server.of("session.update")[0]["session"]["tools"]]
        assert names == ["tasks_add", "tasks_list", "vehicle_control", "vehicle_status"]
        item = server.of("conversation.item.create")[0]["item"]
        assert item["type"] == "function_call_output" and item["call_id"] == "call_1"
        _check_output(json.loads(item["output"]))
        assert len(ui.requests) == 1 and h.of("approval.requested") == []
        assert server.connections == 1
    finally:
        await h.session.stop("test_teardown")
        await h.emotion.close()
        h.repo.close()
        await server.close()


async def test_gpt_live_delegates_the_vehicle_call_and_receives_the_real_result(
    tmp_path: Path,
) -> None:
    server = MockLive(tool="vehicle_control", arguments=ARGUMENTS)
    await server.start()
    ui = AnsweringUi(LIVE_SESSION)
    h = Harness(tmp_path, server, vehicle=ui.bridge)
    await h.session.start()
    try:
        h.speak()
        await until(lambda: bool(server.of("response.create")))
        backend = server.of("session.start")[0]["session"]["delegation"]["responses"]
        assert [t["name"] for t in backend["tools"]][-2:] == ["vehicle_control", "vehicle_status"]
        assert "vehicle_control" in backend["instructions"]
        _check_output(h.outputs()[0])
        assert len(server.of("response.create")) == 1
        assert len(ui.requests) == 1 and h.of("approval.requested") == []
    finally:
        await h.session.stop("test_teardown")
        await h.emotion.close()
        h.repo.close()
        await server.close()
