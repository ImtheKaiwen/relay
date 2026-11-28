"""Composition of kaiwen-agent's public tool pipeline for Relay.

Order enforced by ``ToolExecutor`` (kaiwen-agent docs/policy.md): validate input ->
permissions + policy -> approval -> idempotency -> execute -> audit. Relay only
supplies the allowlisted registry, trusted context and the interactive gate. No
second tool loop exists: the voice provider proposes, this runtime decides.

Emotion output is deliberately **not** a parameter of anything here: tool
authority cannot depend on an emotion estimate (AGENTS.md "Tek yetki").
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Literal

from kaiwen_agent import AgentContext, ToolExecutor
from kaiwen_agent.exceptions import (
    ApprovalDeniedError,
    ApprovalRequiredError,
    IdempotencyConflictError,
    PermissionDeniedError,
    ToolArgumentsError,
    ToolNotFoundError,
    ToolTimeoutError,
    ToolValidationError,
)
from kaiwen_agent.tools import ToolRegistry
from kaiwen_agent.tools.definition import ToolDefinition
from kaiwen_agent.types import ToolCall

from relay_runtime.approvals.gate import InteractiveApprovalGate
from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.storage.tasks_repository import TasksRepository
from relay_runtime.tools.tasks import (
    PERMISSION_READ,
    PERMISSION_WRITE,
    TASKS_SERVICE,
    task_tools,
)
from relay_runtime.tools.vehicle import (
    PERMISSION_SIMULATE,
    VEHICLE_SERVICE,
    vehicle_tools,
)
from relay_runtime.vehicle.bridge import VehicleBridge

logger = logging.getLogger(__name__)

LOCAL_TENANT = "relay-local"
LOCAL_USER = "relay-local-user"
AGENT_ID = "relay-voice-assistant"

Outcome = Literal["succeeded", "denied", "failed"]


@dataclass(frozen=True, slots=True)
class ToolCallRequest:
    """A provider-proposed call, already bound to a trusted session/turn."""

    session_id: str
    turn_id: int
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCallOutcome:
    call_id: str
    tool_name: str
    outcome: Outcome
    error_code: ErrorCode | None
    public_result: dict[str, Any]
    provider_output: dict[str, Any]


class RelayToolRuntime:
    def __init__(
        self,
        *,
        repository: TasksRepository,
        approval_gate: InteractiveApprovalGate,
        metrics: RuntimeMetrics | None = None,
        tools: tuple[ToolDefinition, ...] | None = None,
        vehicle: VehicleBridge | None = None,
    ) -> None:
        default = task_tools() + (vehicle_tools() if vehicle is not None else ())
        self._registry = ToolRegistry(tools if tools is not None else default)
        self._vehicle = vehicle
        self._executor = ToolExecutor(approval_gate=approval_gate)
        self._repository = repository
        self._metrics = metrics or RuntimeMetrics()
        granted = {PERMISSION_READ, PERMISSION_WRITE}
        # Narrow and separate: it only moves the on-screen simulation (tools/vehicle.py).
        if vehicle is not None:
            granted.add(PERMISSION_SIMULATE)
        self._permissions = frozenset(granted)

    @property
    def tool_names(self) -> tuple[str, ...]:
        return tuple(d.name for d in self._registry.definitions())

    async def tasks_snapshot(self) -> list[dict[str, Any]]:
        """Current persisted tasks for the trusted local owner (what the Tasks panel shows)."""
        tasks = await self._repository.list(LOCAL_USER)
        return [t.public() for t in tasks]

    def provider_tool_schemas(self) -> list[dict[str, Any]]:
        """Provider-neutral function declarations for the allowlisted tools."""
        return [
            {
                "name": d.name,
                "description": d.description,
                "parameters": _inline_refs(d.input_schema),
            }
            for d in self._registry.definitions()
        ]

    def _context(self, request: ToolCallRequest) -> AgentContext:
        return AgentContext(
            session_id=request.session_id,
            tenant_id=LOCAL_TENANT,
            user_id=LOCAL_USER,
            agent_id=AGENT_ID,
            conversation_id=request.session_id,
            trace_id=f"{request.session_id}:{request.turn_id}",
            environment="desktop",
            permissions=self._permissions,
            services={TASKS_SERVICE: self._repository, VEHICLE_SERVICE: self._vehicle},
            metadata={"turn_id": request.turn_id, "call_id": request.call_id},
        )

    async def execute(self, request: ToolCallRequest) -> ToolCallOutcome:
        started = time.perf_counter()
        try:
            definition = self._registry.get(request.name)
        except ToolNotFoundError:
            logger.info("rejected unknown tool proposal")
            return _failure(request, "denied", ErrorCode.TOOL_UNKNOWN)
        call = ToolCall(id=request.call_id, name=request.name, arguments=request.arguments)
        try:
            result = await self._executor.execute(
                definition,
                call,
                self._context(request),
                execution_scope=request.session_id,
            )
        except ApprovalDeniedError:
            return _failure(request, "denied", ErrorCode.TOOL_DENIED)
        except (ApprovalRequiredError, PermissionDeniedError):
            return _failure(request, "denied", ErrorCode.TOOL_DENIED)
        except (ToolArgumentsError, ToolValidationError):
            return _failure(request, "failed", ErrorCode.TOOL_INVALID_ARGUMENTS)
        except (ToolTimeoutError, IdempotencyConflictError):
            return _failure(request, "failed", ErrorCode.TOOL_FAILED)
        except Exception:
            logger.exception("tool execution failed")
            return _failure(request, "failed", ErrorCode.TOOL_FAILED)
        finally:
            self._metrics.tool_round_trip.record((time.perf_counter() - started) * 1000.0)
        output = result.output if isinstance(result.output, dict) else {"value": result.output}
        provider_output = {"ok": True, **output}
        # A tool may report a refusal in its result (a vehicle part the model lacks, busy, no
        # answer). It "succeeded" only if at least one requested change was accepted.
        refused = provider_output["ok"] is False and not output.get("accepted")
        code = output.get("error_code")
        return ToolCallOutcome(
            call_id=request.call_id,
            tool_name=request.name,
            outcome="failed" if refused else "succeeded",
            error_code=ErrorCode(code) if code else None,
            public_result=output,
            provider_output=provider_output,
        )


def _inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Provider function declarations get a self-contained schema (no ``$defs``/``$ref``)."""
    definitions = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return walk(definitions[node["$ref"].rsplit("/", 1)[-1]])
        return {key: walk(value) for key, value in node.items() if key != "$defs"}

    result = walk(schema)
    assert isinstance(result, dict)
    return result


def _failure(request: ToolCallRequest, outcome: Outcome, code: ErrorCode) -> ToolCallOutcome:
    # Model-facing output is a fixed code: no stack traces or argument echoes.
    return ToolCallOutcome(
        call_id=request.call_id,
        tool_name=request.name,
        outcome=outcome,
        error_code=code,
        public_result={"error_code": code.value},
        provider_output={"ok": False, "error_code": code.value},
    )
