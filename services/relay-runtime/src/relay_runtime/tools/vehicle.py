"""Product tools ``vehicle.control`` / ``vehicle.status``: the 3D vehicle SIMULATION only.

Authority is the narrow permission ``vehicle:simulate``: it moves parts of a drawing on this
computer, every effect can be undone by another command, and nothing here is, or may become,
connected to a real vehicle, CAN bus, OBD port or other hardware. That is why these calls do
not ask the user for approval (product decision, WP-05D.3); no other tool's policy changes.

The runtime does not hold the vehicle's state. The UI's ``VehicleController`` is the only
authority (the manual panel uses the same one); a call is sent there and the tool result is
what it answered.
"""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from kaiwen_agent import AgentContext, tool
from kaiwen_agent.tools.definition import ToolDefinition
from pydantic import BaseModel, ConfigDict, Field, model_validator

from relay_runtime.vehicle.bridge import VehicleBridge

VEHICLE_SERVICE: Final[str] = "relay.vehicle"
PERMISSION_SIMULATE: Final[str] = "vehicle:simulate"
CONTROL_TOOL: Final[str] = "vehicle.control"
STATUS_TOOL: Final[str] = "vehicle.status"
MAX_ACTIONS: Final[int] = 8

# Mirrors the UI contract (packages/vehicle/src/control.ts). Parts a model may lack are listed
# on purpose: asking for them must reach the vehicle and come back as "unsupported".
Target = Literal[
    "door.driver",
    "door.passenger",
    "door.all",
    "door.front_left",
    "door.front_right",
    "door.rear_left",
    "door.rear_right",
    "window.front_left",
    "window.front_right",
    "window.rear_left",
    "window.rear_right",
    "window.all",
    "hood",
    "trunk",
    "mirror.left",
    "mirror.right",
    "roof",
]
Light = Literal[
    "headlights.low",
    "headlights.high",
    "indicator.left",
    "indicator.right",
    "hazard",
    "interior",
]
View = Literal["overview", "front", "left", "rear", "right"]

_FIELDS: Final[dict[str, frozenset[str]]] = {
    "set_opening": frozenset({"target", "percent"}),
    "set_light": frozenset({"light", "on"}),
    "set_view": frozenset({"view"}),
    "reset": frozenset(),
}


class VehicleAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["set_opening", "set_light", "set_view", "reset"]
    target: Target | None = Field(default=None, description="set_opening: which part")
    percent: Annotated[int, Field(ge=0, le=100)] | None = Field(
        default=None, description="set_opening: 0 closed, 100 fully open"
    )
    light: Light | None = Field(default=None, description="set_light: which lamp")
    on: bool | None = Field(default=None, description="set_light: true on, false off")
    view: View | None = Field(default=None, description="set_view: camera side")

    @model_validator(mode="after")
    def _exact_fields(self) -> VehicleAction:
        given = frozenset(
            name
            for name in ("target", "percent", "light", "on", "view")
            if getattr(self, name) is not None
        )
        if given != _FIELDS[self.type]:
            raise ValueError("fields do not match the action type")
        return self

    def command(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class VehicleControlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commands: Annotated[list[VehicleAction], Field(min_length=1, max_length=MAX_ACTIONS)]


class VehicleStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _bridge(context: AgentContext) -> VehicleBridge:
    bridge = context.services.get(VEHICLE_SERVICE)
    if not isinstance(bridge, VehicleBridge):
        raise RuntimeError("vehicle bridge is not composed")
    return bridge


async def _ask(context: AgentContext, commands: list[dict[str, Any]]) -> dict[str, Any]:
    turn_id = context.metadata.get("turn_id")
    if not context.session_id or not isinstance(turn_id, int):
        raise RuntimeError("trusted session binding missing")
    return await _bridge(context).request(context.session_id, turn_id, commands)


@tool(
    name=CONTROL_TOOL,
    description=(
        "Control the 3D vehicle shown on screen (a simulation, not a real car). Put every "
        "requested action of one utterance into one call, in order. Turkish: 'sürücü kapısı' = "
        "door.driver, 'yolcu kapısı' = door.passenger, 'sağ/sol kapı' = door.front_right / "
        "door.front_left (the car's own sides, never the camera's), 'iki/tüm kapılar' = "
        "door.all, 'ön kapak' = hood, 'bagaj' = trunk, 'camlar' = window.all, 'farlar' = "
        "headlights.low, 'dörtlüler' = hazard, 'sol/sağ sinyal' = indicator.left/right. "
        "aç = percent 100, kapat = 0, yarıya kadar = 50, yüzde otuz = 30. 'her şeyi eski "
        "haline getir' = reset. Call it even for parts the car may not have: the result says "
        "unsupported. The result means ACCEPTED; parts may still be moving."
    ),
    input_model=VehicleControlInput,
    permissions={PERMISSION_SIMULATE},
    side_effect="reversible",
    requires_approval=False,
    idempotent=True,
    timeout_seconds=5.0,
)
async def vehicle_control(context: AgentContext, arguments: BaseModel) -> dict[str, Any]:
    assert isinstance(arguments, VehicleControlInput)
    return await _ask(context, [action.command() for action in arguments.commands])


@tool(
    name=STATUS_TOOL,
    description=(
        "Read the 3D vehicle: which parts and lamps this model has, how far each part is open "
        "(current and target), which lamps are on, the camera view. Read-only."
    ),
    input_model=VehicleStatusInput,
    permissions={PERMISSION_SIMULATE},
    side_effect="none",
    requires_approval=False,
    timeout_seconds=5.0,
)
async def vehicle_status(context: AgentContext, arguments: BaseModel) -> dict[str, Any]:
    del arguments
    return await _ask(context, [])


def vehicle_tools() -> tuple[ToolDefinition, ...]:
    return (vehicle_control, vehicle_status)
