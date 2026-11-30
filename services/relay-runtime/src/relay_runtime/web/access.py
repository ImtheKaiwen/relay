"""Who may connect, how often, and how many paid sessions are left."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from collections import deque
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

logger = logging.getLogger(__name__)

LOGIN_PER_ADDRESS_PER_MINUTE: Final[int] = 5
LOGIN_PER_MINUTE: Final[int] = 30
MAX_TOKENS_PER_USER: Final[int] = 4
_MAX_TRACKED_ADDRESSES: Final[int] = 1024


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class AccessControl:
    """Access codes -> short-lived random tokens. Only token digests are kept in memory."""

    def __init__(
        self,
        users: Mapping[str, str],
        ttl_s: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._users = {name: _digest(code) for name, code in users.items()}
        self._ttl = ttl_s
        self._clock = clock
        self._tokens: dict[str, tuple[str, float]] = {}
        self._attempts: dict[str, deque[float]] = {}
        self._all: deque[float] = deque()

    def allow_attempt(self, address: str) -> bool:
        now = self._clock()
        if len(self._attempts) >= _MAX_TRACKED_ADDRESSES:
            self._attempts.clear()
        mine = self._attempts.setdefault(address, deque())
        for window in (mine, self._all):
            while window and now - window[0] > 60:
                window.popleft()
        if len(mine) >= LOGIN_PER_ADDRESS_PER_MINUTE or len(self._all) >= LOGIN_PER_MINUTE:
            return False
        mine.append(now)
        self._all.append(now)
        return True

    def login(self, code: str) -> tuple[str, str] | None:
        offered = _digest(code)
        found: str | None = None
        for name, expected in self._users.items():  # every user, to keep timing flat
            if hmac.compare_digest(offered, expected):
                found = name
        if found is None:
            return None
        self._expire()
        mine = [key for key, (name, _) in self._tokens.items() if name == found]
        for key in mine[: max(0, len(mine) - MAX_TOKENS_PER_USER + 1)]:
            del self._tokens[key]
        token = secrets.token_hex(32)
        self._tokens[_digest(token)] = (found, self._clock() + self._ttl)
        return found, token

    def user_for(self, token: str) -> str | None:
        self._expire()
        entry = self._tokens.get(_digest(token))
        return entry[0] if entry else None

    def revoke(self, token: str) -> None:
        self._tokens.pop(_digest(token), None)

    def _expire(self) -> None:
        now = self._clock()
        for key in [k for k, (_, until) in self._tokens.items() if until <= now]:
            del self._tokens[key]


class DailyBudget:
    """Paid sessions per UTC day, per user and in total; survives a restart.

    A session is counted when it is constructed, whether or not it succeeds, so failures can
    never cause uncontrolled paid retries.
    """

    def __init__(
        self,
        path: Path,
        per_user: int,
        total: int,
        today: Callable[[], str] = lambda: datetime.now(UTC).date().isoformat(),
    ) -> None:
        self._path = path
        self.per_user = per_user
        self._total = total
        self._today = today
        self._day = ""
        self._used: dict[str, int] = {}
        self._broken = False
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            self._day = str(saved["day"])
            self._used = {str(k): int(v) for k, v in saved["used"].items()}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # An unreadable ledger must not hand out fresh paid sessions.
            logger.error("live budget file unreadable: paid sessions are disabled")
            self._broken = True

    def _roll(self) -> None:
        if self._day != self._today():
            self._day, self._used = self._today(), {}

    def remaining(self, user: str) -> int:
        if self._broken:
            return 0
        self._roll()
        return max(
            0,
            min(
                self.per_user - self._used.get(user, 0),
                self._total - sum(self._used.values()),
            ),
        )

    def consume(self, user: str) -> None:
        self._roll()
        self._used[user] = self._used.get(user, 0) + 1
        try:
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"day": self._day, "used": self._used}), encoding="utf-8"
            )
            temporary.replace(self._path)
        except OSError:
            logger.error("live budget could not be saved: paid sessions are disabled")
            self._broken = True

    def for_user(self, user: str) -> UserBudget:
        return UserBudget(self, user)


class UserBudget:
    """The ``LiveBudget`` one user's runtime sees."""

    def __init__(self, shared: DailyBudget, user: str) -> None:
        self._shared = shared
        self._user = user

    def limit(self) -> int:
        return self._shared.per_user

    def remaining(self) -> int:
        return self._shared.remaining(self._user)

    def consume(self) -> None:
        self._shared.consume(self._user)
