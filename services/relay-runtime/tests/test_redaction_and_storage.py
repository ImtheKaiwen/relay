"""Log redaction canary + SQLite migration/idempotency (T-011, T-016)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from relay_runtime.composition.root import SecretHolder
from relay_runtime.contracts.audio_frame import AudioFrameError, WireAudioFrame, decode_frame
from relay_runtime.observability.redaction import REDACTED, RedactingFilter, SecretRegistry
from relay_runtime.storage.tasks_repository import TasksRepository


@pytest.mark.security
def test_registered_and_pattern_secrets_are_redacted(caplog: pytest.LogCaptureFixture) -> None:
    registry = SecretRegistry()
    registry.register("my-literal-secret-value")
    logger = logging.getLogger("relay.test.redaction")
    handler = logging.Handler()
    records: list[logging.LogRecord] = []
    handler.emit = records.append  # type: ignore[method-assign]
    handler.addFilter(RedactingFilter(registry))
    logger.addHandler(handler)
    try:
        logger.warning("key=%s token=%s", "sk-proj-abcdefghijklmnop123", "a" * 64)
        logger.warning("literal %s", "my-literal-secret-value")
        try:
            raise ValueError("boom sk-abcdefghijklmnopqrstu")
        except ValueError:
            logger.exception("failure")
    finally:
        logger.removeHandler(handler)
    rendered = " ".join(r.getMessage() + (r.exc_text or "") for r in records)
    assert "sk-proj-abcdefghijklmnop123" not in rendered
    assert "a" * 64 not in rendered
    assert "my-literal-secret-value" not in rendered
    assert "sk-abcdefghijklmnopqrstu" not in rendered
    assert rendered.count(REDACTED) >= 4


@pytest.mark.security
def test_secret_holder_never_reprs_key() -> None:
    holder = SecretHolder()
    holder.set_openai_key("sk-test-holder-0123456789abcdef")
    assert "sk-test-holder" not in repr(holder)
    holder.clear()
    assert holder.openai_key() is None


def test_migrations_are_idempotent_and_versioned(tmp_path: Path) -> None:
    path = tmp_path / "relay.db"
    TasksRepository(path).close()
    repo = TasksRepository(path)  # re-open: no re-run
    assert repo.schema_version == 1
    repo.close()


async def test_idempotency_key_prevents_duplicates(repo: TasksRepository) -> None:
    first, created = await repo.add(
        owner_id="u", title="A", notes=None, due_at=None, idempotency_key="k1"
    )
    again, created_again = await repo.add(
        owner_id="u", title="A", notes=None, due_at=None, idempotency_key="k1"
    )
    assert created and not created_again and first.task_id == again.task_id
    with pytest.raises(ValueError):
        await repo.add(owner_id="u", title="B", notes=None, due_at=None, idempotency_key="k1")
    assert await repo.count() == 1


async def test_owner_scoping(repo: TasksRepository) -> None:
    await repo.add(owner_id="alice", title="A", notes=None, due_at=None, idempotency_key="a")
    await repo.add(owner_id="bob", title="B", notes=None, due_at=None, idempotency_key="b")
    assert [t.title for t in await repo.list("alice")] == ["A"]


def test_audio_frame_round_trip_and_rejections() -> None:
    frame = WireAudioFrame(sequence=7, turn_id=2, timestamp_ms=140, payload=b"\x01\x00" * 320)
    decoded = decode_frame(frame.encode())
    assert decoded == frame
    with pytest.raises(AudioFrameError):
        decode_frame(b"XX" + frame.encode()[2:])
    with pytest.raises(AudioFrameError):
        decode_frame(frame.encode()[:10])
    with pytest.raises(AudioFrameError):
        decode_frame(frame.encode() + b"\x00")  # odd PCM16 length
