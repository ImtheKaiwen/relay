from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from relay_runtime.approvals.gate import ApprovalEvent
from relay_runtime.storage.tasks_repository import TasksRepository


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[TasksRepository]:
    repository = TasksRepository(tmp_path / "relay-test.db")
    yield repository
    repository.close()


class EventSink:
    def __init__(self) -> None:
        self.events: list[ApprovalEvent] = []

    async def __call__(self, event: ApprovalEvent) -> None:
        self.events.append(event)

    def of(self, kind: str) -> list[ApprovalEvent]:
        return [e for e in self.events if e.kind == kind]


@pytest.fixture
def sink() -> EventSink:
    return EventSink()
