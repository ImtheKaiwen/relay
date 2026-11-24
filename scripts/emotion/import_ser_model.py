"""Copy a third-party SER runtime folder into .local/models/emotion/ser_v5_runtime with verification.

    python scripts/emotion/import_ser_model.py <source_dir> [--dest <dir>]

Checks: no symlinks / reparse points, no path traversal, no files outside the source tree. Copies every
file once, then verifies file count, sizes and SHA-256 against the source and writes
``relay-import-manifest.json`` (hashes only; no weights are embedded). Nothing is executed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DEST = REPO / ".local" / "models" / "emotion" / "ser_v5_runtime"
MANIFEST = "relay-import-manifest.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_link(path: Path) -> bool:
    st = path.lstat()
    reparse = getattr(st, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
    )
    return path.is_symlink() or bool(reparse)


def scan(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    root_real = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in [*dirnames, *filenames]:
            p = Path(dirpath, name)
            if is_link(p):
                raise SystemExit(f"refusing symlink/reparse point: {p}")
            if root_real not in p.resolve().parents and p.resolve() != root_real:
                raise SystemExit(f"path escapes source tree: {p}")
        for name in filenames:
            p = Path(dirpath, name)
            rel = p.relative_to(root).as_posix()
            if ".." in rel.split("/") or rel.startswith("/") or ":" in rel:
                raise SystemExit(f"unsafe relative path: {rel}")
            files[rel] = p
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    args = ap.parse_args()
    src, dest = args.source.resolve(), args.dest.resolve()
    if REPO not in dest.parents:
        raise SystemExit("destination must be inside the repository")
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"destination not empty: {dest} (no silent overwrite)")
    files = scan(src)
    src_info = {rel: (p.stat().st_size, sha256(p)) for rel, p in files.items()}
    for rel, p in files.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, target)
    copied = scan(dest)
    problems = [r for r in files if r not in copied]
    problems += [
        r
        for r, p in copied.items()
        if r not in src_info or (p.stat().st_size, sha256(p)) != src_info[r]
    ]
    if problems or len(copied) != len(files):
        raise SystemExit(f"verification FAILED: {problems[:5]}")
    manifest = {
        "schema": 1,
        "source_name": src.name,
        "file_count": len(files),
        "total_bytes": sum(s for s, _ in src_info.values()),
        "files": {
            r: {"bytes": s, "sha256": h} for r, (s, h) in sorted(src_info.items())
        },
    }
    (dest / MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"OK {len(files)} files, {manifest['total_bytes']} bytes -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
