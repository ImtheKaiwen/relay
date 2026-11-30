"""Every part of Relay carries the same version; a release tag must match it.

    python scripts/release/check_version.py              # consistency only
    python scripts/release/check_version.py v0.1.0-rc.1  # and the tag

The Python package uses the PEP 440 spelling (0.1.0rc1) of the same version.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = re.compile(r"^\d+\.\d+\.\d+(-rc\.\d+)?$")


def _search(path: str, pattern: str) -> str:
    found = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.MULTILINE)
    if not found:
        raise SystemExit(f"no version in {path}")
    return found.group(1)


def versions() -> dict[str, str]:
    found = {
        path: json.loads((ROOT / path).read_text(encoding="utf-8"))["version"]
        for path in (
            "apps/desktop/src-tauri/tauri.conf.json",
            "apps/desktop/package.json",
            "apps/web/package.json",
            "packages/ui/package.json",
            "packages/vehicle/package.json",
        )
    }
    found["apps/desktop/src-tauri/Cargo.toml"] = _search(
        "apps/desktop/src-tauri/Cargo.toml", r'^version = "([^"]+)"'
    )
    return found


def python_spelling(version: str) -> str:
    return version.replace("-rc.", "rc")


def main(argv: list[str]) -> int:
    found = versions()
    expected = found["apps/desktop/src-tauri/tauri.conf.json"]
    if not VERSION.match(expected):
        print(f"version {expected!r} is neither x.y.z nor x.y.z-rc.N")
        return 1
    wrong = {path: v for path, v in found.items() if v != expected}
    for path, pattern in (
        ("services/relay-runtime/pyproject.toml", r'^version = "([^"]+)"'),
        ("services/relay-runtime/src/relay_runtime/__init__.py", r'__version__: Final\[str\] = "([^"]+)"'),
    ):
        value = _search(path, pattern)
        if value != python_spelling(expected):
            wrong[path] = value
    if wrong:
        print(f"expected {expected}, found: {wrong}")
        return 1
    if len(argv) > 1 and argv[1] != f"v{expected}":
        print(f"tag {argv[1]!r} does not match version {expected}")
        return 1
    print(expected)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
