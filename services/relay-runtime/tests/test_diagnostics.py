from __future__ import annotations

import json
from pathlib import Path

from relay_runtime.observability.diagnostics import Diagnostics


def test_only_allowlisted_identifier_values_are_written(tmp_path: Path) -> None:
    log = Diagnostics(tmp_path)
    log.record(
        "tool.completed",
        tool_name="tasks.add",
        outcome="succeeded",
        title="Su içmek",
        code="not a code: sk-secret value",
        count=1,
        database=str(tmp_path / "relay.db"),
    )
    entry = json.loads(log.path.read_text(encoding="utf-8"))
    assert entry["tool_name"] == "tasks.add" and entry["count"] == 1
    assert entry["database"].endswith("relay.db")
    assert "title" not in entry and "code" not in entry


def test_log_is_rotated_when_it_grows(tmp_path: Path) -> None:
    log = Diagnostics(tmp_path)
    log.path.write_text("x" * (300 * 1024), encoding="utf-8")
    log.record("runtime.started")
    assert log.path.stat().st_size < 1024
    assert log.path.with_suffix(".log.1").exists()
