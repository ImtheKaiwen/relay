"""Secret redaction for every log sink (04 §3, AGENTS.md "Veri minimizasyonu").

Registered secrets (e.g. the OpenAI key handed over by the Rust host) are replaced
verbatim; well-known credential shapes are masked even if never registered.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
from typing import Final

REDACTED: Final[str] = "[REDACTED]"

_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    # OpenAI-style keys (sk-..., sk-proj-..., sk-svcacct-...)
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    # Bearer tokens in headers
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"),
    # Long hex tokens (session tokens, nonces): 32+ hex chars
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),
)


class SecretRegistry:
    """Thread-safe set of literal secrets that must never be emitted."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Counted: the web server hands the same key to several runtimes, and one of them
        # going away must not stop the others' redaction.
        self._secrets: dict[str, int] = {}

    def register(self, secret: str) -> None:
        if len(secret) < 6:
            # Very short values would redact ordinary words; refuse silently.
            return
        with self._lock:
            self._secrets[secret] = self._secrets.get(secret, 0) + 1

    def unregister(self, secret: str) -> None:
        with self._lock:
            left = self._secrets.get(secret, 0) - 1
            if left > 0:
                self._secrets[secret] = left
            else:
                self._secrets.pop(secret, None)

    def redact(self, text: str) -> str:
        with self._lock:
            secrets = sorted(self._secrets, key=len, reverse=True)
        for secret in secrets:
            text = text.replace(secret, REDACTED)
        for pattern in _PATTERNS:
            text = pattern.sub(REDACTED, text)
        return text


GLOBAL_SECRETS: Final[SecretRegistry] = SecretRegistry()


class RedactingFilter(logging.Filter):
    """Logging filter that renders the record and replaces secrets in-place."""

    def __init__(self, registry: SecretRegistry = GLOBAL_SECRETS) -> None:
        super().__init__()
        self._registry = registry

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        record.msg = self._registry.redact(message)
        record.args = None
        if record.exc_info:
            # Render and redact the traceback, then drop the raw exception object.
            formatter = logging.Formatter()
            record.exc_text = self._registry.redact(formatter.formatException(record.exc_info))
            record.exc_info = None
        return True


NOISY_SECRET_LOGGERS: tuple[str, ...] = ("websockets", "websockets.client", "websockets.server")


def configure_logging(level: str = "INFO") -> None:
    """Route all logs to stderr through the redaction filter (stdout is protocol-only)."""
    handler = logging.StreamHandler(sys.stderr)
    handler.addFilter(RedactingFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper() if level.upper() in logging.getLevelNamesMapping() else "INFO")
    # Third-party transports log raw handshake headers (incl. Authorization) at DEBUG.
    # Never let them reach a handler, regardless of RELAY_LOG_LEVEL (defense in depth).
    for name in NOISY_SECRET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
