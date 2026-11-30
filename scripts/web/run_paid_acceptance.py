"""One approved batch of real-provider sessions against the local web stack, then tear down.

    # free: the same plan with the scripted provider
    uv run --project services/relay-runtime python scripts/web/run_paid_acceptance.py --dry-run
    # PAID (only after the budget is approved)
    uv run --project services/relay-runtime python scripts/web/run_paid_acceptance.py \
        --approved-budget-usd 2.00

Guards, none of which can be exceeded by retrying:
* a fixed list of six sessions, each run once - a failure is reported, never repeated;
* every session ends after at most 120 s (the product's own limit);
* the backend's daily budget allows exactly as many paid sessions as the plan has;
* before each session the measured spend plus that session's reserve must fit the budget.

The key comes from ``OPENAI_API_KEY`` or the Windows Credential Manager entry Relay saved.
It is handed to the backend container through the environment only: never printed, written
to a file or put on a command line. The containers are removed at the end.
Cost is computed from the usage counts the provider reported, with the prices below; Realtime
audio and text tokens are not separated there, so all are priced as audio (an upper bound).
Speech is synthetic (Windows voice): this is not a physical microphone test.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".local" / "wp06r1" / "paid"
VEHICLE = ROOT / ".local" / "vehicle"
# USD, from https://developers.openai.com/api/docs/pricing (read 2026-11-30).
LIVE_PER_MINUTE = 0.05
LUNA = {"input": 0.10, "cached": 0.01, "output": 0.50}  # per 1M tokens
REALTIME = {"input": 32.0, "cached": 0.40, "output": 64.0}  # per 1M audio tokens
PLAN = [  # (provider, scenario group, reserve in USD)
    ("gpt-live-1", "drive", 0.12),
    ("gpt-live-1", "rest", 0.12),
    ("gpt-live-1", "task", 0.12),
    ("gpt-live-1.1", "drive", 0.12),
    ("gpt-realtime", "drive-rest", 0.60),
    ("gpt-realtime", "rest-task", 0.60),
]
DOCKER = shutil.which("docker") or r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"


def stored_key() -> str | None:
    """Relay's own credential entry. The value is returned to the caller and shown nowhere."""

    class Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
        ]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    pointer = ctypes.POINTER(Credential)()
    if not advapi.CredReadW("openai-api-key.app.relay.desktop", 1, 0, ctypes.byref(pointer)):
        return None
    try:
        blob = bytes(ctypes.string_at(pointer.contents.CredentialBlob, pointer.contents.CredentialBlobSize))
    finally:
        advapi.CredFree(pointer)
    for encoding in ("utf-16-le", "utf-8"):
        text = blob.decode(encoding, "ignore").strip("\x00 ")
        if text.startswith("sk-"):
            return text
    return None


def cost(provider: str, summary: dict) -> float:
    tokens_in = summary.get("input_tokens", 0)
    cached = summary.get("cached_tokens", 0)
    out = summary.get("output_tokens", 0)
    price = REALTIME if provider == "gpt-realtime" else LUNA
    total = ((tokens_in - cached) * price["input"] + cached * price["cached"] + out * price["output"]) / 1e6
    if provider != "gpt-realtime":
        # If the provider reported no seconds, count the whole session.
        seconds = summary.get("usage_seconds") or summary.get("duration_ms", 120_000) / 1000
        total += seconds * LIVE_PER_MINUTE / 60
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--approved-budget-usd", type=float)
    args = parser.parse_args()
    if not args.dry_run and args.approved_budget_usd is None:
        parser.error("either --dry-run or --approved-budget-usd")
    key = None
    if not args.dry_run:
        key = os.environ.get("OPENAI_API_KEY") or stored_key()
        if not key:
            print("no key: set OPENAI_API_KEY or save the key in Relay first", file=sys.stderr)
            return 2
    OUT.mkdir(parents=True, exist_ok=True)
    clips = OUT / "clips"
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / "scripts/web/make_speech.ps1"), "-Out", str(clips)],
        check=True, capture_output=True,
    )
    code = secrets.token_urlsafe(24)
    env = os.environ | {
        "RELAY_WEB_USERS": f"kabul:{code}",
        "RELAY_WEB_ALLOW_TEST_PROVIDER": "1" if args.dry_run else "0",
        "RELAY_WEB_ALLOW_LIVE": "0" if args.dry_run else "1",
        "RELAY_WEB_LIVE_PER_USER_PER_DAY": str(len(PLAN)),
        "RELAY_WEB_LIVE_PER_DAY": str(len(PLAN)),
        "RELAY_VEHICLE_DIR": str(VEHICLE if (VEHICLE / "vehicle.glb").is_file() else ROOT / "deploy/web/vehicle"),
        "OPENAI_API_KEY": key or "",
    }
    # Its own project name, so the user's stack and its data are never touched.
    compose = [DOCKER, "compose", "-p", "relay-acceptance", "-f", str(ROOT / "deploy/web/compose.yaml")]
    spent, results = 0.0, []
    try:
        subprocess.run([*compose, "down", "-v"], env=env, check=True, capture_output=True)
        subprocess.run([*compose, "up", "-d", "--build", "--wait"], env=env, check=True, capture_output=True)
        for index, (provider, group, reserve) in enumerate(PLAN):
            if not args.dry_run and spent + reserve > args.approved_budget_usd:
                results.append({"provider": provider, "group": group, "result": "SKIPPED_BUDGET"})
                continue
            folder = OUT / ("dry" if args.dry_run else "real") / f"{index + 1}-{provider}-{group}"
            command = [sys.executable, str(ROOT / "scripts/web/voice_acceptance.py"),
                       "--url", "https://localhost:8443", "--code", code, "--clips", str(clips),
                       "--out", str(folder), "--group", group, "--angle", "d3d11",
                       "--provider", "fake" if args.dry_run else provider]
            if "RELAY_VEHICLE_DIR" in env and not (VEHICLE / "vehicle.glb").is_file():
                command.append("--no-car")
            # The access code is a throwaway for this run on localhost; the API key is not here.
            run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 env={k: v for k, v in env.items() if k != "OPENAI_API_KEY"} | {"PYTHONIOENCODING": "utf-8"},
                                 timeout=600)
            print(f"--- {index + 1} {provider} {group}\n{run.stdout}")
            if run.returncode != 0 and "passed" not in run.stdout:
                print(run.stderr[-1500:])
            time.sleep(2)
            log = subprocess.run([*compose, "exec", "-T", "relay", "cat", "/data/users/kabul/diagnostics.log"],
                                 env=env, capture_output=True, text=True, encoding="utf-8").stdout
            summaries = [json.loads(line) for line in log.splitlines() if '"session.summary"' in line]
            summary = summaries[-1] if len(summaries) > len([r for r in results if "summary" in r]) else {}
            amount = 0.0 if args.dry_run else (cost(provider, summary) if summary else reserve)
            spent += amount
            results.append({"provider": provider, "group": group, "result": "PASS" if run.returncode == 0 else "FAIL",
                            "usd": round(amount, 4), "summary": summary})
            print(f"spent so far: {spent:.3f} USD")
    finally:
        subprocess.run([*compose, "down", "-v"], env=env, capture_output=True)
    (OUT / ("summary-dry.json" if args.dry_run else "summary-real.json")).write_text(
        json.dumps({"spent_usd": round(spent, 4), "sessions": results}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    for row in results:
        print(row["provider"], row["group"], row["result"], row.get("usd", ""))
    print(f"total {spent:.3f} USD")
    return 0 if all(r["result"] == "PASS" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
