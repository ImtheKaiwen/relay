"""Check what a built installer would put on a machine, from the generated NSIS script.

    python scripts/release/verify_installer.py <installer.nsi> [--internal]

A distributable installer must contain no emotion model, vehicle model, recording, database,
log or environment file, and must carry the third-party notices. ``--internal`` allows (and
requires) the emotion model: that installer is never published.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN = (".glb", ".gltf", ".blend", ".wav", ".mp3", ".db", ".log", ".env", ".pem", ".key")
MODEL = (".onnx",)


def installed_files(script: str) -> list[str]:
    return re.findall(r'^\s*File /a "/oname=([^"]+)"', script, re.MULTILINE)


def problems(files: list[str], *, internal: bool) -> list[str]:
    lower = [f.lower() for f in files]
    found = [f"forbidden file: {f}" for f in lower if f.endswith(FORBIDDEN)]
    models = [f for f in lower if f.endswith(MODEL) and "emotion" in f.replace("\\", "/")]
    if internal and not models:
        found.append("internal build without the emotion model")
    if not internal:
        found += [f"model in a distributable build: {f}" for f in lower if f.endswith(MODEL)]
        found += [f"model folder in a distributable build: {f}" for f in lower if "ser_v5" in f]
    if not any(f.endswith("relay-runtime.exe") for f in lower):
        found.append("the sidecar is missing")
    if "third_party_notices.txt" not in lower:
        found.append("third-party notices are missing")
    return found


def main(argv: list[str]) -> int:
    internal = "--internal" in argv
    script = Path(argv[1]).read_text(encoding="utf-8-sig", errors="replace")
    files = installed_files(script)
    # The reviewed-hash list of the emotion code is data about the model, not the model.
    files = [f for f in files if not f.lower().endswith("ser_v5_reviewed.json")]
    if not files:
        print("no installed files found: not a Tauri NSIS script?")
        return 1
    found = problems(files, internal=internal)
    for line in found[:20]:
        print("FAIL", line)
    print(f"{len(files)} files, {'internal' if internal else 'distributable'}: "
          f"{'OK' if not found else f'{len(found)} problem(s)'}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
