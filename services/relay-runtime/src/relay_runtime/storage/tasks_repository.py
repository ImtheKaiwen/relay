"""SQLite task repository with numbered migrations and idempotent inserts.

Blocking ``sqlite3`` calls run in a worker thread so they never stall the asyncio
loop that also carries voice media (07 §5: no DB work on the media path).
There is intentionally **no** credentials table (02 §9).
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

TaskStatus = Literal["open", "done"]

MIGRATIONS: Final[tuple[str, ...]] = (
    # 1: tasks
    """
    CREATE TABLE tasks (
        task_id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
        notes TEXT CHECK (notes IS NULL OR length(notes) <= 1000),
        due_at TEXT,
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
        created_at TEXT NOT NULL,
        idempotency_key TEXT NOT NULL UNIQUE
    );
    CREATE INDEX tasks_owner_status ON tasks(owner_id, status);
    """,
)


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    owner_id: str
    title: str
    notes: str | None
    due_at: str | None
    status: TaskStatus
    created_at: str

    def public(self) -> dict[str, object]:
        """User-visible projection (no owner/idempotency internals)."""
        return {
            "task_id": self.task_id,
            "title": self.title,
            "notes": self.notes,
            "due_at": self.due_at,
            "status": self.status,
            "created_at": self.created_at,
        }


class TasksRepository:
    def __init__(self, path: Path | str) -> None:
        self._path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._path, check_same_thread=False, isolation_level=None)
        self._conn.execute("PRAGMA foreign_keys = ON")
        if self._path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._migrate()

    @property
    def schema_version(self) -> int:
        with self._lock:
            return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def _migrate(self) -> None:
        with self._lock:
            current = int(self._conn.execute("PRAGMA user_version").fetchone()[0])
            for index, script in enumerate(MIGRATIONS, start=1):
                if index <= current:
                    continue
                self._conn.execute("BEGIN IMMEDIATE")
                try:
                    for statement in filter(None, (s.strip() for s in script.split(";"))):
                        self._conn.execute(statement)
                    self._conn.execute(f"PRAGMA user_version = {index}")
                    self._conn.execute("COMMIT")
                except BaseException:
                    self._conn.execute("ROLLBACK")
                    raise

    # ------------------------------------------------------------------ sync core
    def _exists_sync(self, owner_id: str, task_id: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM tasks WHERE owner_id = ? AND task_id = ?", (owner_id, task_id)
            ).fetchone()
        return row is not None

    async def exists(self, owner_id: str, task_id: str) -> bool:
        return await asyncio.to_thread(self._exists_sync, owner_id, task_id)

    def _add_sync(
        self,
        *,
        owner_id: str,
        title: str,
        notes: str | None,
        due_at: str | None,
        idempotency_key: str,
    ) -> tuple[Task, bool]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                existing = self._conn.execute(
                    "SELECT task_id, owner_id, title, notes, due_at, status, created_at "
                    "FROM tasks WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    self._conn.execute("COMMIT")
                    task = Task(*existing)
                    if task.owner_id != owner_id or task.title != title:
                        raise ValueError("idempotency key reused with different task")
                    return task, False
                task = Task(
                    task_id=f"task-{uuid.uuid4().hex[:16]}",
                    owner_id=owner_id,
                    title=title,
                    notes=notes,
                    due_at=due_at,
                    status="open",
                    created_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                )
                self._conn.execute(
                    "INSERT INTO tasks (task_id, owner_id, title, notes, due_at, status, "
                    "created_at, idempotency_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        task.task_id,
                        task.owner_id,
                        task.title,
                        task.notes,
                        task.due_at,
                        task.status,
                        task.created_at,
                        idempotency_key,
                    ),
                )
                self._conn.execute("COMMIT")
                return task, True
            except BaseException:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    def _list_sync(self, owner_id: str, status: TaskStatus | None, limit: int) -> list[Task]:
        query = (
            "SELECT task_id, owner_id, title, notes, due_at, status, created_at FROM tasks "
            "WHERE owner_id = ?"
        )
        params: list[object] = [owner_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC, task_id LIMIT ?"
        params.append(limit)
        with self._lock:
            return [Task(*row) for row in self._conn.execute(query, params).fetchall()]

    def count_sync(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0])

    # ------------------------------------------------------------------ async API
    async def add(
        self,
        *,
        owner_id: str,
        title: str,
        notes: str | None,
        due_at: str | None,
        idempotency_key: str,
    ) -> tuple[Task, bool]:
        return await asyncio.to_thread(
            self._add_sync,
            owner_id=owner_id,
            title=title,
            notes=notes,
            due_at=due_at,
            idempotency_key=idempotency_key,
        )

    async def list(
        self, owner_id: str, status: TaskStatus | None = None, limit: int = 50
    ) -> list[Task]:
        return await asyncio.to_thread(self._list_sync, owner_id, status, limit)

    async def count(self) -> int:
        return await asyncio.to_thread(self.count_sync)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
