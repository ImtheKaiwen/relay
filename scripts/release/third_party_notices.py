"""Write THIRD_PARTY_NOTICES.txt: every shipped dependency, its licence and licence text.

    services/relay-runtime/.venv/Scripts/python.exe scripts/release/third_party_notices.py

Sources: the installed Python environment (runtime + packaging groups), ``pnpm licenses list
--prod`` and ``cargo metadata``. A package without a licence file is listed with its declared
licence only; those are named at the top so they can be checked.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "THIRD_PARTY_NOTICES.txt"
NAMES = ("license", "licence", "copying", "notice")
# Development tools present in the environment but never shipped.
NOT_SHIPPED = {
    "pytest", "pytest-asyncio", "ruff", "pyright", "jsonschema", "jsonschema-specifications",
    "referencing", "rpds-py", "nodeenv", "iniconfig", "pluggy", "psutil", "pyinstaller",
    "pyinstaller-hooks-contrib", "altgraph", "pefile", "relay-runtime", "pygments",
}


def texts(folder: Path) -> list[str]:
    found = []
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.name.lower().startswith(NAMES):
                found.append(path.read_text(encoding="utf-8", errors="replace").strip())
    return found


def python_packages() -> list[tuple[str, str, str, list[str]]]:
    rows = []
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        if name.lower() in NOT_SHIPPED:
            continue
        declared = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
        if not declared or len(declared) > 80:
            classifiers = dist.metadata.get_all("Classifier") or []
            declared = ", ".join(c.split("::")[-1].strip() for c in classifiers if c.startswith("License ::"))
        files = [
            Path(str(dist.locate_file(f))).read_text(encoding="utf-8", errors="replace").strip()
            for f in (dist.files or [])
            if f.name.lower().startswith(NAMES) and ".dist-info" in str(f)
        ]
        rows.append((name, dist.version, declared or "see text", files))
    return rows


def npm_packages() -> list[tuple[str, str, str, list[str]]]:
    pnpm = shutil.which("pnpm") or "pnpm"
    raw = subprocess.run(
        [pnpm, "licenses", "list", "--prod", "--json"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    rows = []
    for licence, packages in json.loads(raw).items():
        for package in packages:
            if package["name"].startswith("@relay/"):
                continue
            paths = package.get("paths") or []
            rows.append(
                (package["name"], ", ".join(package.get("versions", [])), licence,
                 texts(Path(paths[0])) if paths else [])
            )
    return rows


def cargo_packages() -> list[tuple[str, str, str, list[str]]]:
    raw = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--filter-platform", "x86_64-pc-windows-msvc"],
        cwd=ROOT / "apps/desktop/src-tauri", capture_output=True, check=True,
    ).stdout.decode("utf-8")
    data = json.loads(raw)
    used = {node["id"] for node in data["resolve"]["nodes"]}
    return [
        (p["name"], p["version"], p.get("license") or "see text", texts(Path(p["manifest_path"]).parent))
        for p in data["packages"]
        if p["id"] in used and p["source"] is not None
    ]


def main() -> int:
    sections = [
        ("Python (sidecar and web backend)", python_packages()),
        ("JavaScript (user interface)", npm_packages()),
        ("Rust (desktop host)", cargo_packages()),
    ]
    missing = [f"{n} {v}" for _, rows in sections for n, v, _, files in rows if not files]
    lines = [
        "RELAY - THIRD-PARTY NOTICES",
        "",
        "Relay includes the open-source software listed below. Each remains under its own licence.",
        "The Inter font (SIL OFL 1.1) and three.js (MIT) ship with their licence files in the UI.",
        "The sidecar executable starts with the PyInstaller bootloader (GPL-2.0 with a special exception",
        "that permits distributing it with any application).",
        "",
        f"Packages listed with their declared licence only (no licence file in the package): "
        f"{', '.join(sorted(missing)) or 'none'}",
        "",
    ]
    for title, rows in sections:
        lines += ["=" * 78, title, "=" * 78]
        lines += [f"{name} {version} - {licence}" for name, version, licence, _ in sorted(rows)]
        lines.append("")
    seen: dict[str, list[str]] = {}
    for _, rows in sections:
        for name, version, _, files in rows:
            for text in files:
                seen.setdefault(text, []).append(f"{name} {version}")
    lines += ["=" * 78, "Licence texts", "=" * 78]
    for text, owners in sorted(seen.items(), key=lambda item: item[1]):
        lines += ["", "-" * 78, "Applies to: " + ", ".join(sorted(set(owners))), "-" * 78, text]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {sum(len(r) for _, r in sections)} packages, {OUT.stat().st_size} bytes, "
          f"{len(missing)} without a licence file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
