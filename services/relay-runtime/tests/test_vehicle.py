"""vehicle.control: phrases, policy, and the runtime <-> UI exchange over the real WebSocket.

The UI here is a stand-in that answers like the VehicleController; the real controller and
3D model are exercised by the packaged probe (scripts/windows/ui_voice.py).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from pydantic import ValidationError

from relay_runtime.agent.tool_runtime import RelayToolRuntime, ToolCallRequest
from relay_runtime.approvals.gate import InteractiveApprovalGate
from relay_runtime.composition.root import RuntimeApp
from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.ipc.ws_server import RuntimeWsServer
from relay_runtime.providers import fake_vehicle
from relay_runtime.providers.openai_gateway import build_tool_declarations
from relay_runtime.tools.tasks import task_tools
from relay_runtime.tools.vehicle import VehicleAction, vehicle_tools
from tests.test_ws_server import (
    Client,
    _authed,
    runtime,  # noqa: F401 - pytest fixture  # pyright: ignore[reportUnusedImport]
)

pytestmark = pytest.mark.integration

Runtime = tuple[RuntimeWsServer, str, RuntimeApp]
OPENINGS = ("door.front_left", "door.front_right", "hood")
LIGHTS = ("headlights.low", "indicator.left", "indicator.right", "hazard")


def opening(target: str, percent: int) -> dict[str, Any]:
    return {"type": "set_opening", "target": target, "percent": percent}


def light(name: str, on: bool) -> dict[str, Any]:
    return {"type": "set_light", "light": name, "on": on}


def view(name: str) -> dict[str, Any]:
    return {"type": "set_view", "view": name}


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Sürücü kapısını aç.", [opening("door.driver", 100)]),
        ("Sağ kapıyı kapat.", [opening("door.front_right", 0)]),
        ("İki kapıyı da aç.", [opening("door.all", 100)]),
        ("Yolcu kapısını yarıya kadar aç.", [opening("door.passenger", 50)]),
        ("Sürücü kapısını yüzde otuz aç.", [opening("door.driver", 30)]),
        ("Farları yak.", [light("headlights.low", True)]),
        ("Farları söndür.", [light("headlights.low", False)]),
        ("Dörtlüleri aç.", [light("hazard", True)]),
        ("Sol sinyali yak.", [light("indicator.left", True)]),
        ("Aracı önden göster.", [view("front")]),
        ("Arkadan göster.", [view("rear")]),
        ("Her şeyi eski haline getir.", [{"type": "reset"}]),
        ("Camları yarıya kadar indir.", [opening("window.all", 50)]),
        ("Bagajı aç.", [opening("trunk", 100)]),
        (
            "İki kapıyı aç, farları yak ve aracı önden göster.",
            [opening("door.all", 100), light("headlights.low", True), view("front")],
        ),
        (
            "Sol kapıyı kapatırken sağ kapıyı aç.",
            [opening("door.front_left", 0), opening("door.front_right", 100)],
        ),
        (
            "Farları kapat ve dörtlüleri aç.",
            [light("headlights.low", False), light("hazard", True)],
        ),
    ],
)
def test_documented_sentences(sentence: str, expected: list[dict[str, Any]]) -> None:
    assert fake_vehicle.parse(sentence) == expected
    for command in expected:
        assert VehicleAction.model_validate(command).command() == command


def test_an_ambiguous_door_is_asked_about_and_other_talk_is_ignored() -> None:
    assert fake_vehicle.parse("Kapıyı yüzde otuz aç.") == fake_vehicle.WHICH_DOOR
    assert fake_vehicle.parse("Bugün hava nasıl?") is None


@pytest.mark.security
@pytest.mark.parametrize(
    "bad",
    [
        {"type": "set_opening", "target": "door.driver"},
        {"type": "set_opening", "target": "door.driver", "percent": 101},
        {"type": "set_opening", "target": "engine", "percent": 1},
        {"type": "set_light", "light": "hazard", "on": True, "target": "hood"},
        {"type": "reset", "view": "front"},
        {"type": "run_script", "code": "alert(1)"},
    ],
)
def test_the_tool_schema_refuses_anything_outside_the_contract(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        VehicleAction.model_validate(bad)


@pytest.mark.security
def test_only_the_simulation_tools_are_new_and_task_policy_is_unchanged() -> None:
    control, status = vehicle_tools()
    assert control.permissions == status.permissions == frozenset({"vehicle:simulate"})
    assert not control.requires_approval and not status.requires_approval
    add, listing = task_tools()
    assert add.requires_approval and add.permissions == frozenset({"tasks:write"})
    assert not listing.requires_approval


def test_provider_declarations_are_self_contained(runtime: Runtime) -> None:  # noqa: F811
    _, _, app = runtime
    declarations, reverse = build_tool_declarations(app.tools.provider_tool_schemas())
    assert reverse["vehicle_control"] == "vehicle.control"
    assert reverse["vehicle_status"] == "vehicle.status"
    text = json.dumps([d.parameters for d in declarations])
    assert "$ref" not in text and "$defs" not in text


class Ui:
    """Answers like the controller of the local model (two front doors, front lid)."""

    def __init__(self, client: Client, session_id: str) -> None:
        self.client = client
        self.session_id = session_id
        self.seen: list[list[dict[str, Any]]] = []
        self.openings = {name: 0 for name in OPENINGS}

    def answer(self, command: dict[str, Any]) -> dict[str, Any]:
        if command["type"] == "set_opening":
            target = command["target"]
            ids = {
                "door.driver": ["door.front_left"],
                "door.passenger": ["door.front_right"],
                "door.all": ["door.front_left", "door.front_right"],
            }.get(target, [target] if target in OPENINGS else [])
            if not ids:
                return {"ok": False, "error": "unsupported", "target": target}
            for name in ids:
                self.openings[name] = command["percent"]
            return {"ok": True, "changed": True, "targets": ids}
        return {"ok": True, "changed": True, "targets": []}

    def reply(self, request: dict[str, Any]) -> dict[str, Any]:
        self.seen.append(request["commands"])
        return {
            "protocol": "vehicle/1",
            "session_id": self.session_id,
            "vehicle_request_id": request["vehicle_request_id"],
            "results": [self.answer(c) for c in request["commands"]],
            "state": {
                "ready": True,
                "visible": True,
                "driver_side": "left",
                # Still moving: nothing has arrived yet.
                "openings": {n: {"current": 0, "target": t} for n, t in self.openings.items()},
                "lights": {name: False for name in LIGHTS},
                "view": "overview",
            },
        }

    async def request(self) -> dict[str, Any]:
        return (await self.client.next_event("vehicle.command", timeout=5))["payload"]

    async def serve(self) -> dict[str, Any]:
        request = await self.request()
        rid = await self.client.send("vehicle.result", self.reply(request))
        assert (await self.client.result(rid))["ok"]
        return request

    async def say(self, text: str) -> None:
        await self.client.send("session.input_text", {"text": text})

    async def spoken(self) -> str:
        event = await self.client.next_event("transcript.final", timeout=5, speaker="assistant")
        return str(event["payload"]["text"])


async def _session(triple: Runtime) -> tuple[Ui, RuntimeApp]:
    server, token, app = triple
    client = await _authed(server, token)
    rid = await client.send(
        "session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"}
    )
    session_id = (await client.result(rid))["data"]["session_id"]
    return Ui(client, session_id), app


async def test_speech_to_tool_to_ui_to_result_without_approval(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, app = await _session(runtime)
    await ui.say("İki kapıyı aç, farları yak ve aracı önden göster.")
    request = await ui.serve()
    assert request["protocol"] == "vehicle/1"
    assert [c["type"] for c in request["commands"]] == ["set_opening", "set_light", "set_view"]
    completed = (await ui.client.next_event("tool.completed", timeout=5))["payload"]
    assert completed["tool_name"] == "vehicle.control" and completed["outcome"] == "succeeded"
    result = completed["public_result"]
    assert result["ok"] and result["accepted"] == 3
    assert "still moving" in result["note"]
    text = await ui.spoken()
    assert text == "Kapılar açılıyor; farlar açık; araç önden gösteriliyor."
    assert "açıldı" not in text
    assert app.approval_gate.pending_count == 0
    assert app.metrics.vehicle_round_trip.summary().count == 1


async def test_unsupported_and_mixed_requests_are_reported_as_such(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, _ = await _session(runtime)
    await ui.say("Bagajı aç.")
    await ui.serve()
    completed = (await ui.client.next_event("tool.completed", timeout=5))["payload"]
    assert completed["outcome"] == "failed"
    assert completed["error_code"] == "VEHICLE_UNSUPPORTED"
    assert await ui.spoken() == "Bagaj bu modelde desteklenmiyor."

    await ui.say("Sürücü kapısını aç ve bagajı aç.")
    await ui.serve()
    mixed = (await ui.client.next_event("tool.completed", timeout=5))["payload"]
    assert mixed["outcome"] == "succeeded" and mixed["public_result"]["ok"] is False
    assert await ui.spoken() == "Sürücü kapısı açılıyor; bagaj bu modelde desteklenmiyor."


async def test_no_answer_is_unknown_and_late_or_repeated_answers_change_nothing(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, app = await _session(runtime)
    app.vehicle._timeout = 0.2  # pyright: ignore[reportPrivateUsage]
    await ui.say("Farları yak.")
    request = await ui.request()
    completed = (await ui.client.next_event("tool.completed", timeout=5))["payload"]
    assert completed["error_code"] == "VEHICLE_TIMEOUT"
    assert "bilmiyorum" in await ui.spoken()

    late = await ui.client.send("vehicle.result", ui.reply(request))
    assert (await ui.client.result(late))["error_code"] == "VEHICLE_REQUEST_UNKNOWN"

    app.vehicle._timeout = 3.0  # pyright: ignore[reportPrivateUsage]
    await ui.say("Farları yak.")
    answered = await ui.serve()
    again = await ui.client.send("vehicle.result", ui.reply(answered))
    assert (await ui.client.result(again))["error_code"] == "VEHICLE_REQUEST_UNKNOWN"


@pytest.mark.security
async def test_an_answer_for_another_session_is_refused(runtime: Runtime) -> None:  # noqa: F811
    ui, _ = await _session(runtime)
    await ui.say("Farları yak.")
    request = await ui.request()
    forged = {**ui.reply(request), "session_id": "ses-someone-else"}
    rid = await ui.client.send("vehicle.result", forged)
    assert (await ui.client.result(rid))["error_code"] == "VEHICLE_REQUEST_UNKNOWN"
    rid = await ui.client.send("vehicle.result", ui.reply(request))
    assert (await ui.client.result(rid))["ok"]


async def test_rapid_requests_arrive_in_order(runtime: Runtime) -> None:  # noqa: F811
    ui, _ = await _session(runtime)
    for sentence in ("Sürücü kapısını aç.", "Sürücü kapısını kapat.", "Dörtlüleri aç."):
        await ui.say(sentence)
    for _ in range(3):
        await ui.serve()
    assert [c[0].get("percent", c[0].get("light")) for c in ui.seen] == [100, 0, "hazard"]


async def test_stopping_the_session_with_a_request_pending_leaves_nothing_behind(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, app = await _session(runtime)
    await ui.say("Farları yak.")
    request = await ui.request()
    rid = await ui.client.send("session.stop")
    assert (await ui.client.result(rid))["ok"]
    assert app.vehicle.pending_count == 0
    late = await ui.client.send("vehicle.result", ui.reply(request))
    assert not (await ui.client.result(late))["ok"]


async def test_a_dropped_connection_cancels_the_pending_request(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, app = await _session(runtime)
    await ui.say("Farları yak.")
    await ui.request()
    await ui.client.ws.close()
    for _ in range(100):
        if app.session is None and app.vehicle.pending_count == 0:
            break
        await asyncio.sleep(0.02)
    assert app.session is None and app.vehicle.pending_count == 0


@pytest.mark.security
async def test_a_pending_approval_makes_vehicle_changes_busy_and_stays_pending(
    runtime: Runtime,  # noqa: F811
) -> None:
    ui, app = await _session(runtime)
    await ui.say("görev ekle: Lastikleri denetle")
    approval = (await ui.client.next_event("approval.requested", timeout=5))["payload"]
    await ui.say("Farları yak.")
    completed = (
        await ui.client.next_event("tool.completed", timeout=5, tool_name="vehicle.control")
    )["payload"]
    assert completed["error_code"] == "VEHICLE_BUSY"
    assert ui.seen == [] and not [e for e in ui.client.events if e["type"] == "vehicle.command"]
    assert app.approval_gate.pending_count == 1
    assert "onayı" in await ui.spoken()

    # Reading is still allowed: it changes nothing.
    await ui.say("Araç durumu")
    assert (await ui.serve())["commands"] == []

    rid = await ui.client.send(
        "approval.respond",
        {
            "approval_id": approval["approval_id"],
            "decision": "approve",
            "params_hash": approval["params_hash"],
        },
    )
    assert (await ui.client.result(rid))["ok"]
    added = await ui.client.next_event("tool.completed", timeout=5, tool_name="tasks.add")
    assert added["payload"]["outcome"] == "succeeded"
    await ui.say("Farları yak.")
    await ui.serve()


@pytest.mark.security
async def test_the_same_provider_call_is_not_sent_twice(runtime: Runtime) -> None:  # noqa: F811
    ui, app = await _session(runtime)
    call = ToolCallRequest(
        session_id=ui.session_id,
        turn_id=1,
        call_id="call-repeat",
        name="vehicle.control",
        arguments={"commands": [light("hazard", True)]},
    )
    first = asyncio.create_task(app.tools.execute(call))
    await ui.serve()
    second = await app.tools.execute(call)
    assert (await first).provider_output == second.provider_output
    assert len(ui.seen) == 1


async def test_invalid_arguments_never_reach_the_ui(runtime: Runtime) -> None:  # noqa: F811
    ui, app = await _session(runtime)
    outcome = await app.tools.execute(
        ToolCallRequest(
            session_id=ui.session_id,
            turn_id=1,
            call_id="call-bad",
            name="vehicle.control",
            arguments={"commands": [{"type": "set_opening", "target": "hood", "percent": 900}]},
        )
    )
    assert outcome.error_code is ErrorCode.TOOL_INVALID_ARGUMENTS
    assert app.vehicle.pending_count == 0


async def test_without_a_vehicle_bridge_there_is_no_vehicle_tool_or_permission(
    repo: Any,
) -> None:
    async def publish(_event: Any) -> None:
        return None

    tools = RelayToolRuntime(repository=repo, approval_gate=InteractiveApprovalGate(publish))
    assert set(tools.tool_names) == {"tasks.add", "tasks.list"}
