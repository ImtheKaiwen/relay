"""Record the voice visuals and measure what they cost, on the web demo (synthetic levels).

    pnpm build:web; (cd apps/web && pnpm exec vite preview)     # http://localhost:1421
    msedge --remote-debugging-port=9345 --user-data-dir=<empty dir> --no-first-run
           --disable-backgrounding-occluded-windows http://localhost:1421
    uv run --project services/relay-runtime python scripts/windows/ui_anim.py <out-dir>

No microphone, runtime or provider is involved. CPU is the process CPU time Chromium reports for
the page's renderer and for the GPU process; GPU load is the Windows "GPU Engine" counter of the
GPU process. Needs ffmpeg on PATH for the recording.
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from websockets.sync.client import connect

HERE = Path(__file__).parent
PORT = 9345
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
_probe = (HERE / "csp_probe.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "probe_lib"}
sys.argv = ["ui_anim", str(OUT), str(PORT)]
exec(compile(_probe[: _probe.index("BUTTON = ")], "csp_probe.py", "exec"), _ns)  # noqa: S102
# Edge may open its own dialogs as "pages": attach to the demo's target explicitly.
targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
demo = next(t for t in targets if t["type"] == "page" and ":1421" in t["url"])
page = _ns["Page"].__new__(_ns["Page"])
page.ws, page.seq = connect(demo["webSocketDebuggerUrl"], max_size=2**26), 0

version = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version"))
browser = connect(version["webSocketDebuggerUrl"], max_size=2**26)


def processes() -> list[dict[str, Any]]:
    browser.send(json.dumps({"id": 1, "method": "SystemInfo.getProcessInfo"}))
    while True:
        message = json.loads(browser.recv())
        if message.get("id") == 1:
            return message["result"]["processInfo"]


def cpu(kind: str) -> float:
    return sum(p["cpuTime"] for p in processes() if p["type"].lower() == kind)


def gpu_percent(seconds: int) -> float | None:
    pid = next((p["id"] for p in processes() if p["type"].lower() == "gpu"), None)
    if pid is None:
        return None
    command = (
        f"$s = Get-Counter '\\GPU Engine(pid_{pid}_*)\\Utilization Percentage' -SampleInterval 1 "
        f"-MaxSamples {seconds} -ErrorAction SilentlyContinue; "
        "($s | ForEach-Object { ($_.CounterSamples | Measure-Object CookedValue -Sum).Sum } "
        "| Measure-Object -Average).Average"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, check=False)
    text = out.stdout.strip().replace(",", ".")
    return round(float(text), 2) if text else None


COUNT = (
    "window.__draws = {}; if (!window.__wrapped) { window.__wrapped = true;"
    " const original = CanvasRenderingContext2D.prototype.clearRect;"
    " CanvasRenderingContext2D.prototype.clearRect = function (...a) { const slot = this.canvas.dataset.slot;"
    " if (slot) window.__draws[slot] = (window.__draws[slot] || 0) + 1; return original.apply(this, a); }; } 1"
)


def scene(name: str) -> None:
    page.js(f"[...document.querySelectorAll('button')].find(b => b.textContent.trim() === {json.dumps(name)}).click(); 1")


def measure(seconds: int = 8) -> dict[str, Any]:
    time.sleep(1.0)
    page.js(COUNT)
    renderer, gpu = cpu("renderer"), cpu("gpu")
    started = time.time()
    load = gpu_percent(seconds)
    time.sleep(max(0.0, seconds - (time.time() - started)))
    elapsed = time.time() - started
    draws = page.js("window.__draws")
    return {
        "renderer_cpu_percent_of_one_core": round(100 * (cpu("renderer") - renderer) / elapsed, 2),
        "gpu_process_cpu_percent_of_one_core": round(100 * (cpu("gpu") - gpu) / elapsed, 2),
        "gpu_engine_percent": load,
        "draws_per_second": {k: round(v / elapsed, 1) for k, v in draws.items()},
    }


def record(theme: str, steps: list[tuple[str, float]]) -> None:
    page.js(f"document.documentElement.dataset.theme = '{theme}'; 1")
    box = page.js(
        "(() => { const r = document.querySelector('[data-slot=voice-dock]').getBoundingClientRect();"
        " return {x: r.x, y: r.y, width: Math.floor(r.width / 2) * 2, height: Math.floor(r.height / 2) * 2}; })()"
    )
    frames = OUT / f"frames-{theme}"
    frames.mkdir(exist_ok=True)
    times: list[float] = []
    for label, seconds in steps:
        scene(label)
        end = time.time() + seconds
        while time.time() < end:
            data = page.call("Page.captureScreenshot", format="png", clip={**box, "scale": 1})["data"]
            (frames / f"{len(times):05d}.png").write_bytes(base64.b64decode(data))
            times.append(time.time())
    lines = []
    for i, stamp in enumerate(times):
        duration = (times[i + 1] - stamp) if i + 1 < len(times) else 0.05
        lines += [f"file '{i:05d}.png'", f"duration {duration:.4f}"]
    (frames / "list.txt").write_text("\n".join(lines), encoding="utf-8")
    target = OUT / f"voice-dock-{theme}.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(frames / "list.txt"),
         "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18", str(target)],
        check=True,
    )
    rate = len(times) / (times[-1] - times[0])
    print(f"{target.name}: {len(times)} frames, captured at {rate:.1f} fps")


page.call("Page.enable")
page.call("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1, mobile=False)
page.call("Page.bringToFront")
page.call("Page.reload")
time.sleep(3.0)

report: dict[str, Any] = {}
page.js("document.documentElement.dataset.theme = 'dark'; 1")
for label in ("Hazır", "Dinliyorum", "İşleniyor", "Relay konuşuyor", "İzin bekliyor"):
    scene(label)
    report[label] = measure()

scene("Dinliyorum")
page.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
report["Dinliyorum + hareket azaltma"] = measure(5)
page.call("Emulation.setEmulatedMedia", features=[])

# Narrow window, scrolled away from the dock: the canvases are off screen.
page.call("Emulation.setDeviceMetricsOverride", width=683, height=384, deviceScaleFactor=1, mobile=False)
page.js("document.querySelector('[data-slot=dashboard]').scrollTo(0, 100000); 1")
report["Dinliyorum, ekran dışında"] = measure(5)

page.call("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1, mobile=False)
time.sleep(1.0)
steps = [("Hazır", 2.0), ("Dinliyorum", 4.0), ("İşleniyor", 3.0), ("Relay konuşuyor", 4.0), ("İzin bekliyor", 2.0)]
for theme in ("dark", "light"):
    record(theme, steps)
    report_name = OUT / "perf.json"
    report_name.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(report, indent=1, ensure_ascii=False))
