"""Print the CHANGELOG section of one version.

    python scripts/release/release_notes.py 0.1.0-rc.1
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[2] / "CHANGELOG.md"


def section(text: str, version: str) -> str | None:
    found = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.MULTILINE | re.DOTALL
    )
    return found.group(1).strip() if found else None


def main(argv: list[str]) -> int:
    notes = section(CHANGELOG.read_text(encoding="utf-8"), argv[1])
    if not notes:
        print(f"no CHANGELOG section for {argv[1]}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write((notes + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
