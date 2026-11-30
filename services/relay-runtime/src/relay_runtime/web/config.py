"""Server settings, read once from the environment. Secrets never leave this process."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

MIN_ACCESS_CODE: Final[int] = 16
_USER_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class WebConfig:
    users: Mapping[str, str] = field(repr=False)  # name -> access code
    public_origin: str
    data_dir: Path
    static_dir: Path
    vehicle_dir: Path | None = None
    openai_api_key: str | None = field(default=None, repr=False)
    allow_live: bool = False
    allow_test_provider: bool = False
    host: str = "127.0.0.1"
    port: int = 8080
    max_connections: int = 4
    live_per_user_per_day: int = 5
    live_per_day: int = 20
    token_ttl_s: int = 8 * 3600
    idle_timeout_s: int = 900
    trust_forwarded_for: bool = False

    def __post_init__(self) -> None:
        if not self.users:
            raise ConfigError("RELAY_WEB_USERS is empty: nobody could sign in")
        codes = list(self.users.values())
        for name, code in self.users.items():
            if not _USER_NAME.match(name):
                raise ConfigError(f"user name not allowed: {name!r}")
            if len(code) < MIN_ACCESS_CODE:
                raise ConfigError(f"access code of {name!r} is shorter than {MIN_ACCESS_CODE}")
        if len(set(codes)) != len(codes):
            raise ConfigError("two users share an access code")
        parts = urlsplit(self.public_origin)
        local = parts.hostname in {"localhost", "127.0.0.1"}
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ConfigError("RELAY_WEB_PUBLIC_ORIGIN must be https (http only for localhost)")
        if not parts.netloc or parts.path not in {"", "/"} or parts.query or parts.fragment:
            raise ConfigError("RELAY_WEB_PUBLIC_ORIGIN must be an origin, without a path")
        if self.allow_live and not self.openai_api_key:
            raise ConfigError("RELAY_WEB_ALLOW_LIVE needs OPENAI_API_KEY on the server")
        if self.live_per_user_per_day > 10:
            raise ConfigError("RELAY_WEB_LIVE_PER_USER_PER_DAY may be at most 10")
        if min(self.max_connections, self.port) < 1:
            raise ConfigError("connection limit and port must be positive")


def _flag(env: Mapping[str, str], name: str) -> bool:
    return env.get(name, "").strip() == "1"


def _number(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number") from None
    if value < 0:
        raise ConfigError(f"{name} must not be negative")
    return value


def parse_users(raw: str) -> dict[str, str]:
    users: dict[str, str] = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        name, separator, code = item.partition(":")
        if not separator or name in users:
            raise ConfigError("RELAY_WEB_USERS must be name:code pairs with distinct names")
        users[name] = code
    return users


def load_config(env: Mapping[str, str] | None = None) -> WebConfig:
    env = os.environ if env is None else env
    vehicle = env.get("RELAY_WEB_VEHICLE_DIR", "").strip()
    return WebConfig(
        users=parse_users(env.get("RELAY_WEB_USERS", "")),
        public_origin=env.get("RELAY_WEB_PUBLIC_ORIGIN", "").strip().rstrip("/"),
        data_dir=Path(env.get("RELAY_WEB_DATA_DIR", "data")),
        static_dir=Path(env.get("RELAY_WEB_STATIC_DIR", "web")),
        vehicle_dir=Path(vehicle) if vehicle else None,
        openai_api_key=env.get("OPENAI_API_KEY", "").strip() or None,
        allow_live=_flag(env, "RELAY_WEB_ALLOW_LIVE"),
        allow_test_provider=_flag(env, "RELAY_WEB_ALLOW_TEST_PROVIDER"),
        host=env.get("RELAY_WEB_HOST", "127.0.0.1"),
        port=_number(env, "RELAY_WEB_PORT", 8080),
        max_connections=_number(env, "RELAY_WEB_MAX_CONNECTIONS", 4),
        live_per_user_per_day=_number(env, "RELAY_WEB_LIVE_PER_USER_PER_DAY", 5),
        live_per_day=_number(env, "RELAY_WEB_LIVE_PER_DAY", 20),
        idle_timeout_s=_number(env, "RELAY_WEB_IDLE_TIMEOUT_S", 900),
        trust_forwarded_for=_flag(env, "RELAY_WEB_TRUST_PROXY"),
    )
