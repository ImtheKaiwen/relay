"""Content-free session diagnostics written next to the task database (WP-04.4).

One JSON object per line in ``<data_dir>/diagnostics.log``. Only fixed field names and short
identifier-like values are accepted: never speech, transcripts, task titles, tool arguments,
emotion results or credentials. The only path recorded is the task database file, so a user
can prove which database a running Relay actually writes.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

logger = logging.getLogger(__name__)

MAX_BYTES: Final[int] = 256 * 1024
_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "provider_id",
        "model_id",
        "tool_mode",
        "state",
        "reason",
        "tool_name",
        "stage",
        "status",
        "outcome",
        "code",
        "count",
        "backend_responses",
        "provider_error_codes",
        "database",
        "version",
        # session.summary: counts and milliseconds only (providers/wire_trace.py)
        "duration_ms",
        "mic_frames",
        "mic_signal_frames",
        "mic_peak",
        "mic_dropped",
        "mic_forwarded",
        "sent_audio_chunks",
        "sent_audio_bytes",
        "sent_audio_peak",
        "received_audio_chunks",
        "played_frames",
        "connected_ms",
        "ready_ms",
        "speech_ms",
        "response_ms",
        "output_ms",
        "user_transcripts",
        "assistant_transcripts",
        "tool_calls",
        "closed_by_provider",
        "sent_events",
        "received_events",
        "first_mic_ms",
        "last_mic_ms",
        "silence_frames",
        "delegations",
        "backend_responses_total",
        "usage_seconds",
        "input_tokens",
        "cached_tokens",
        "output_tokens",
        "tool_call_ms",
        "tool_result_ms",
        "spoken_after_result_ms",
    }
)
# Identifier-like values only (codes, ids, states); anything else is dropped.
_SAFE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_.,:-]{0,600}$")


class Diagnostics:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "diagnostics.log"

    def record(self, event: str, **fields: object) -> None:
        entry: dict[str, object] = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "event": event,
        }
        for key, value in fields.items():
            if key not in _FIELDS or value is None:
                continue
            if isinstance(value, int):
                entry[key] = value
            elif key == "database":
                entry[key] = str(value)[:400]
            elif isinstance(value, str) and _SAFE.fullmatch(value):
                entry[key] = value
        try:
            if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
                self.path.replace(self.path.with_suffix(".log.1"))
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            logger.warning("diagnostics log is not writable")
