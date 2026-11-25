"""Stage the verified SER v5 runtime files for an INTERNAL installer build (never for CI/public).

    python scripts/windows/stage_emotion_model.py --confirm-internal [--source <ser_v5_runtime dir>]

Copies exactly the files listed in ``ser_v5_reviewed.json`` (int8 model, Silero VAD, the reviewed
Python and parameter files - about 100 MB; the 354 MB fp32 model, WAV samples and docs are left out)
after checking every SHA-256 against that list. The destination is git-ignored. The model's terms
allow integration/measurement use only; the resulting installer is for in-house distribution and must
not be uploaded to GitHub (releases, artifacts) or any public place.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REVIEWED = REPO / "services/relay-runtime/src/relay_runtime/emotion/adapters/ser_v5_reviewed.json"
DEFAULT_SOURCE = REPO / ".local/models/emotion/ser_v5_runtime"
STAGING = REPO / "apps/desktop/src-tauri/resources-staging/emotion/ser_v5_runtime"

NOTICE = """RELAY - SER v5 emotion model files (INTERNAL USE ONLY)

These files belong to the SER v5 runtime package. Its terms (KULLANIM.md) allow integration and
measurement use only and forbid passing the files outside the project or publishing them.
This installer is for in-house distribution. Do not upload it to public locations.
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument(
        "--confirm-internal",
        action="store_true",
        help="acknowledge that the installer built from this stage is for in-house use only",
    )
    args = parser.parse_args()
    if not args.confirm_internal:
        print("refusing: pass --confirm-internal (the model must not leave the company)", file=sys.stderr)
        return 2
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))["files"]
    source = args.source.resolve()
    for rel, meta in reviewed.items():
        path = source / rel
        if not path.is_file():
            print(f"missing: {rel}", file=sys.stderr)
            return 3
        if path.stat().st_size != meta["bytes"] or sha256(path) != meta["sha256"]:
            print(f"hash mismatch (not the reviewed file): {rel}", file=sys.stderr)
            return 4
    if STAGING.exists():
        shutil.rmtree(STAGING)
    total = 0
    for rel in reviewed:
        target = STAGING / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, target)
        total += target.stat().st_size
    (STAGING / "INTERNAL-USE-ONLY.txt").write_text(NOTICE, encoding="utf-8")
    print(f"staged {len(reviewed)} verified files, {total / 2**20:.1f} MiB -> {STAGING}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
