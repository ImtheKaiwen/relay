"""Product tools ``tasks.add`` / ``tasks.list`` registered with kaiwen-agent.

Authorization facts (owner, call identity) come from the trusted ``AgentContext``,
never from model arguments (04 §1.4). ``tasks.add`` requires a one-time user
approval: the PRD leaves auto-approval open (01 §8) and the stricter option wins.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from kaiwen_agent import AgentContext, tool
from kaiwen_agent.tools.definition import ToolDefinition
from pydantic import BaseModel, ConfigDict, Field, field_validator

from relay_runtime.storage.tasks_repository import TasksRepository

TASKS_SERVICE = "relay.tasks"
PERMISSION_READ = "tasks:read"
PERMISSION_WRITE = "tasks:write"


class TasksAddInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: Annotated[str, Field(min_length=1, max_length=200)]
    due_at: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("due_at")
    @classmethod
    def _timezone_aware_iso(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            # Ambiguous local time must be clarified with the user (03 §6).
            raise ValueError("due_at must include a timezone offset")
        return parsed.isoformat()


class TasksListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "done"] | None = None
    limit: Annotated[int, Field(ge=1, le=50)] = 20


def _repo(context: AgentContext) -> TasksRepository:
    repo = context.services.get(TASKS_SERVICE)
    if not isinstance(repo, TasksRepository):
        raise RuntimeError("tasks repository is not composed")
    return repo


def _owner(context: AgentContext) -> str:
    if not context.user_id:
        raise PermissionError("trusted user identity missing")
    return context.user_id


@tool(
    name="tasks.add",
    description=(
        "Add one task to the user's local to-do list. Call this whenever the user asks, in any "
        "language, to add, create, note or remember something on their to-do/tasks list "
        "(Turkish: 'yapılacaklar', 'görevler'). The user is asked to approve every call. "
        "title: the short task name in the user's language, without the request wording."
    ),
    input_model=TasksAddInput,
    permissions={PERMISSION_WRITE},
    side_effect="reversible",
    requires_approval=True,
    idempotent=True,
    timeout_seconds=5.0,
)
async def tasks_add(context: AgentContext, arguments: BaseModel) -> dict[str, Any]:
    assert isinstance(arguments, TasksAddInput)
    call_id = str(context.metadata.get("call_id", ""))
    if not call_id:
        raise RuntimeError("call identity missing")
    task, created = await _repo(context).add(
        owner_id=_owner(context),
        title=arguments.title,
        notes=arguments.notes,
        due_at=arguments.due_at,
        idempotency_key=f"{context.session_id}:{call_id}",
    )
    # Success is reported only after the row is read back from SQLite.
    if not await _repo(context).exists(_owner(context), task.task_id):
        raise RuntimeError("task was not persisted")
    return {"task": task.public(), "created": created}


@tool(
    name="tasks.list",
    description=(
        "List the user's local tasks (Turkish: 'yapılacaklarımı göster'). "
        "Optional status filter: open or done."
    ),
    input_model=TasksListInput,
    permissions={PERMISSION_READ},
    side_effect="none",
    requires_approval=False,
    timeout_seconds=5.0,
)
async def tasks_list(context: AgentContext, arguments: BaseModel) -> dict[str, Any]:
    assert isinstance(arguments, TasksListInput)
    tasks = await _repo(context).list(_owner(context), arguments.status, arguments.limit)
    return {"tasks": [task.public() for task in tasks], "count": len(tasks)}


def task_tools() -> tuple[ToolDefinition, ...]:
    return (tasks_add, tasks_list)


def summarize_call(name: str, arguments: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Fixed, product-owned approval summary + normalized target (no model free text)."""
    if name == "tasks.add":
        title = str(arguments.get("title", ""))[:200]
        target: dict[str, Any] = {"title": title}
        if arguments.get("due_at"):
            target["due_at"] = str(arguments["due_at"])[:40]
        return "approval.tasks_add", target
    if name == "tasks.list":
        return "tool.tasks_list", {}
    if name in {"vehicle.control", "vehicle.status"}:
        return "tool.vehicle", {}
    return "tool.unknown", {}
