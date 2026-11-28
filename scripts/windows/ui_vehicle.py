"""The 3D vehicle in the packaged app: behaviour, lifecycle, isolation and measured cost.

Preconditions: TEST-identifier build with the debug port (see ui_walk.py) and a LOCAL model in
that profile (`<app data>/vehicle/vehicle.glb` and `.json`); the model is never part of the repo.
    $env:RELAY_TEST_EXE = <full path of that relay-desktop.exe>
    uv run --project services/relay-runtime python scripts/windows/ui_vehicle.py <out-dir> <vehicle-dir>

<vehicle-dir> is the profile's vehicle folder: the error and missing-model cases move and restore
the files there. The microphone is never opened. Numbers come from the app's own render counters,
Chromium and Windows performance counters; what cannot be measured is left out.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from ui_isolate import isolate  # noqa: E402

_argv = sys.argv[:]
# The probe library reads a port from argv[2]; hand it only the output directory.
sys.argv = _argv[:2]
_walk = (HERE / "ui_walk.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "walk_lib", "__file__": str(HERE / "ui_walk.py")}
exec(compile(_walk[: _walk.index('page.call("Page.enable")\npage.call(')], "ui_walk.py", "exec"), _ns)  # noqa: S102
page, viewport, click, nav, wait, has, button, theme, AUDIT = (
    _ns[k] for k in ("page", "viewport", "click", "nav", "wait", "has", "button", "theme", "AUDIT")
)
OUT = Path(_argv[1])
OUT.mkdir(parents=True, exist_ok=True)
MODEL_DIR = Path(_argv[2])

results: dict[str, Any] = {}
metrics: dict[str, Any] = {}
failures: list[str] = []


def check(name: str, ok: Any, detail: Any = None) -> None:
    results[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        failures.append(name)


def shot(name: str) -> None:
    page.shot(name)
    (Path(_ns["OUT"]) / f"{name}.png").replace(OUT / f"{name}.png")


def data(key: str) -> str:
    return page.js(f"document.querySelector('[data-slot=vehicle-canvas]')?.dataset.{key} ?? ''")


def frames() -> int:
    return int(data("frames") or 0)


def phase() -> str:
    return page.js("document.querySelector('[data-slot=vehicle-viewer]')?.dataset.phase ?? ''")


def wait_phase(*names: str, seconds: float = 30.0) -> str:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if phase() in names:
            return phase()
        time.sleep(0.1)
    return phase()


def settle(seconds: float = 1.5) -> None:
    time.sleep(seconds)


def stage_box() -> dict[str, float]:
    return page.js("(() => { const r = document.querySelector('[data-slot=vehicle-canvas]').getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; })()")


def drag(dx: int, dy: int = 0, steps: int = 12, pause: float = 0.016) -> None:
    box = stage_box()
    x, y = box["x"] + box["w"] / 2, box["y"] + box["h"] / 2
    page.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    page.call("Input.dispatchMouseEvent", type="mousePressed", button="left", buttons=1, clickCount=1, x=x, y=y)
    for step in range(1, steps + 1):
        page.call("Input.dispatchMouseEvent", type="mouseMoved", button="left", buttons=1, x=x + dx * step / steps, y=y + dy * step / steps)
        time.sleep(pause)
    page.call("Input.dispatchMouseEvent", type="mouseReleased", button="left", clickCount=1, x=x + dx, y=y + dy)


def wheel(delta: int) -> None:
    box = stage_box()
    page.call("Input.dispatchMouseEvent", type="mouseWheel", x=box["x"] + box["w"] / 2, y=box["y"] + box["h"] / 2, deltaX=0, deltaY=delta)


def view(label: str) -> None:
    page.js(f"[...document.querySelectorAll('[data-slot=vehicle-views] button')].find(b => b.textContent === {json.dumps(label)}).click(); 1")
    time.sleep(0.9)


# ------------------------------------------------------------------ Windows process measurements
# Only the test build under test: another Relay may be open and must not be touched.
EXE = os.environ.get("RELAY_TEST_EXE", "")
if not Path(EXE).is_file():
    raise SystemExit("set RELAY_TEST_EXE to the full path of the test relay-desktop.exe")


def powershell(script: str, timeout: int = 90) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, check=False, timeout=timeout).stdout.strip()


def tree() -> dict[int, str]:
    """pid -> kind for the test app and its WebView2 processes."""
    out = powershell(r"""
$all = Get-CimInstance Win32_Process
$ids = New-Object System.Collections.Generic.List[int]
foreach ($r in ($all | Where-Object { $_.ExecutablePath -eq '__EXE__' })) { $ids.Add([int]$r.ProcessId) }
for ($i = 0; $i -lt $ids.Count; $i++) {
  foreach ($c in ($all | Where-Object { $_.ParentProcessId -eq $ids[$i] })) { if (-not $ids.Contains([int]$c.ProcessId)) { $ids.Add([int]$c.ProcessId) } }
}
foreach ($id in $ids) {
  $p = $all | Where-Object { $_.ProcessId -eq $id } | Select-Object -First 1
  $kind = if ($p.Name -eq 'msedgewebview2.exe') { if ($p.CommandLine -match '--type=([a-z\-]+)') { $Matches[1] } else { 'browser' } } else { $p.Name }
  "$id $kind"
}""".replace("__EXE__", EXE.replace("'", "''")))
    return {int(line.split()[0]): line.split()[1] for line in out.splitlines() if line.strip()}


def usage(ids: list[int]) -> tuple[float, list[tuple[int, float, int, int]]]:
    """(timestamp, [(pid, cpu seconds, private bytes, working set)]) read together."""
    out = powershell(
        "[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(); "
        f"Get-Process -Id {','.join(map(str, ids))} -ErrorAction SilentlyContinue | "
        "ForEach-Object { \"$($_.Id) $($_.TotalProcessorTime.TotalMilliseconds) $($_.PrivateMemorySize64) $($_.WorkingSet64)\" }"
    ).splitlines()
    rows = []
    for line in out[1:]:
        pid, cpu, private, working = line.replace(",", ".").split()
        rows.append((int(pid), float(cpu) / 1000, int(private), int(working)))
    return int(out[0]) / 1000, rows


def gpu_sampler(pid: int | None, seconds: int) -> "subprocess.Popen[str] | None":
    if pid is None:
        return None
    script = (
        f"$e = (Get-Counter '\\GPU Engine(pid_{pid}_*)\\Utilization Percentage' -SampleInterval 1 -MaxSamples {seconds} -ErrorAction SilentlyContinue);"
        "$load = ($e | ForEach-Object { ($_.CounterSamples | Measure-Object CookedValue -Sum).Sum } | Measure-Object -Average).Average;"
        f"$m = (Get-Counter '\\GPU Process Memory(pid_{pid}_*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object CookedValue -Sum;"
        '"$load;$($m.Sum)"'
    )
    return subprocess.Popen(["powershell", "-NoProfile", "-Command", script], stdout=subprocess.PIPE, text=True)


def sample(label: str, seconds: float = 8.0, during: Any = None) -> None:
    kinds = tree()
    gpu_pid = next((pid for pid, kind in kinds.items() if kind == "gpu-process"), None)
    counting = has("document.querySelector('[data-slot=vehicle-canvas]')")
    t0, before = usage(list(kinds))
    drawn = frames() if counting else 0
    sampler = gpu_sampler(gpu_pid, int(seconds) - 1)
    if during:
        during(seconds)
    else:
        time.sleep(seconds)
    drawn_after = frames() if counting else 0
    t1, after = usage(list(kinds))
    load = memory = None
    if sampler:
        text = sampler.communicate(timeout=90)[0].strip().replace(",", ".")
        if ";" in text:
            first, second = text.split(";")
            load = round(float(first), 2) if first else None
            memory = round(float(second) / 1048576, 1) if second else None
    start = {pid: cpu for pid, cpu, _, _ in before}
    spent = {pid: cpu - start.get(pid, cpu) for pid, cpu, _, _ in after}
    elapsed = t1 - t0
    metrics[label] = {
        "seconds": round(elapsed, 1),
        "vehicle_frames_per_second": round((drawn_after - drawn) / elapsed, 1),
        "cpu_percent_of_one_core_all_processes": round(100 * sum(spent.values()) / elapsed, 1),
        "cpu_percent_renderer": round(100 * sum(v for pid, v in spent.items() if kinds.get(pid) == "renderer") / elapsed, 1),
        "cpu_percent_gpu_process": round(100 * sum(v for pid, v in spent.items() if kinds.get(pid) == "gpu-process") / elapsed, 1),
        "gpu_engine_percent": load,
        "gpu_dedicated_mb_gpu_process": memory,
        "private_memory_mb_all": round(sum(private for _, _, private, _ in after) / 1048576, 1),
    }


# ------------------------------------------------------------------ minimise the real window
def window() -> int:
    user32 = ctypes.windll.user32
    found: list[int] = []
    ours = set(tree())

    def each(hwnd: int, _: int) -> bool:
        text = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, text, 256)
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if text.value == "Relay" and owner.value in ours and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(each), 0)
    return found[0] if found else 0


# ------------------------------------------------------------------ set up
page.call("Page.enable")
page.call(
    "Page.addScriptToEvaluateOnNewDocument",
    source=(
        "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective+' '+(e.blockedURI||'')));"
        "window.__sent=[];const s=WebSocket.prototype.send;WebSocket.prototype.send=function(d){"
        "if(typeof d==='string'){const m=/\"type\":\\s*\"(session\\.[a-z_]+)\"/.exec(d);if(m)window.__sent.push(m[1]);}return s.call(this,d);};"
    ),
)
viewport(1280, 800)
page.js("localStorage.clear(); 1")
page.call("Page.reload")
wait("document.querySelector('.onboarding')")
time.sleep(0.4)
click("Atla")
wait("document.querySelector('input[type=password]')")
page.js("document.querySelector('[data-page=sub] .btn-ghost').click(); 1")
wait("[...document.querySelectorAll('article')].some(a => /fake/i.test(a.textContent))", 40)
started = time.time()
page.js("[...document.querySelectorAll('article')].find(a => /fake/i.test(a.textContent)).querySelector('.btn-primary').click(); 1")
_ns["answer_emotion_question"]()
check("the real model loads in the garage", wait_phase("ready", "error", "missing") == "ready", phase())
wait("Number(document.querySelector('[data-slot=vehicle-canvas]')?.dataset.frames ?? 0) > 0")
metrics["load"] = {
    "seconds_from_opening_garage_to_first_frame": round(time.time() - started, 2),
    "parse_and_upload_ms": int(data("loadMs")),
}
settle()
metrics["scene"] = {k: int(data(k)) for k in ("drawCalls", "triangles", "textures", "geometries")}
metrics["scene"]["canvas_css_px"] = [round(stage_box()["w"]), round(stage_box()["h"])]
metrics["scene"]["device_pixel_ratio"] = page.js("devicePixelRatio")
metrics["scene"]["renderer"] = page.js("(() => { const g = document.createElement('canvas').getContext('webgl2'); const d = g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'unknown'; })()")
check("one load", data("loads") == "1", data("loads"))
_window = window()
check("the test window takes no mouse or keyboard input from the machine", _window and isolate(_window))

# ------------------------------------------------------------------ demand rendering
still = frames()
time.sleep(4)
check("a still scene draws nothing", frames() == still, {"before": still, "after": frames()})

# ------------------------------------------------------------------ rotate and zoom with the mouse
camera = data("camera")
drag(220, -30)
released = time.time()


def until_still(limit: float = 6.0) -> float:
    """Seconds until two readings half a second apart agree."""
    previous = frames()
    while time.time() - released < limit:
        time.sleep(0.5)
        current = frames()
        if current == previous:
            return round(time.time() - released - 0.5, 1)
        previous = current
    return limit


metrics["seconds_to_still_after_drag"] = until_still()
rotated = data("camera")
check("dragging rotates", rotated.split()[0] != camera.split()[0], {"from": camera, "to": rotated})
rest = frames()
time.sleep(2)
check("drawing stops after the damping settles", frames() == rest and metrics["seconds_to_still_after_drag"] < 6, {"before": rest, "after": frames()})
distance = float(rotated.split()[2])
wheel(-480)
settle()
check("wheel zooms in", float(data("camera").split()[2]) < distance, {"from": distance, "to": data("camera")})
for _ in range(20):
    wheel(900)
settle()
far = float(data("camera").split()[2])
wheel(900)
settle()
check("zoom is bounded", abs(float(data("camera").split()[2]) - far) < 0.05, far)

for label in ("Genel", "Ön", "Sol", "Arka", "Sağ"):
    view(label)
    theme("dark")
    settle(0.6)
    shot(f"view-{label}-dark")
view("Genel")
for value in ("dark", "light"):
    theme(value)
    settle(0.8)
    shot(f"garage-{value}")
    check(f"no saturated UI colour with the car ({value})", not page.js(AUDIT)["offenders"], page.js(AUDIT)["offenders"])

# ------------------------------------------------------------------ pages: camera and model survive, no drawing
view("Sol")
drag(60)
released = time.time()
until_still()
before = {"camera": data("camera"), "frames": frames(), "node": page.js("window.__canvas = document.querySelector('[data-slot=vehicle-canvas]'), 1")}
nav("Görevler")
theme("dark")
theme("light")
time.sleep(2)
hidden_frames = int(page.js("window.__canvas.dataset.frames"))
check("hidden garage draws nothing, even on a theme change", hidden_frames == before["frames"], {"before": before["frames"], "hidden": hidden_frames})
for name in ("Konuşmalar", "Etkinlik", "Ayarlar", "Garaj"):
    nav(name)
settle()
check("camera is kept across pages", data("camera") == before["camera"], {"before": before["camera"], "after": data("camera")})
check("the model is not reloaded", data("loads") == "1" and page.js("window.__canvas === document.querySelector('[data-slot=vehicle-canvas]')"), data("loads"))
nav("Garaj")

# ------------------------------------------------------------------ minimised window
hwnd = window()
if hwnd:
    ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
    time.sleep(1.5)
    visibility = page.js("document.visibilityState")
    mark = frames()
    page.js(f"[...document.querySelectorAll('[data-slot=vehicle-views] button')].find(b => b.textContent === 'Arka').click(); 1")
    time.sleep(2)
    check("minimised window draws nothing", frames() == mark, {"visibility": visibility, "before": mark, "after": frames()})
    metrics["minimised_visibility_state"] = visibility
    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    time.sleep(1.5)
    check("drawing resumes after restore", frames() > mark, {"before": mark, "after": frames()})
else:
    check("window found for the minimise test", False)
view("Genel")

# ------------------------------------------------------------------ widths, sidebar, transcript
layout: dict[str, Any] = {}
CANVAS_FITS = (
    "(() => { const h = document.querySelector('[data-slot=vehicle-host]').getBoundingClientRect(),"
    " c = document.querySelector('[data-slot=vehicle-canvas]').getBoundingClientRect();"
    " return {host: [Math.round(h.width), Math.round(h.height)], canvas: [Math.round(c.width), Math.round(c.height)],"
    " fits: Math.abs(h.width - c.width) <= 1 && Math.abs(h.height - c.height) <= 1, scrollX: document.documentElement.scrollWidth > innerWidth}; })()"
)
for width in (960, 1024, 1280, 1366, 1920):
    viewport(width, 640 if width == 960 else 800)
    settle(0.9)
    layout[str(width)] = page.js(CANVAS_FITS)
    theme("light")
    settle(0.4)
    shot(f"width-{width}")
    if width >= 1100:
        page.key_ctrl_b()
        settle(0.9)
        layout[f"{width} other-sidebar"] = page.js(CANVAS_FITS)
        page.key_ctrl_b()
        settle(0.6)
    click("Transkript paneli")
    settle(0.9)
    sheet = has("document.querySelector('[data-slot=sheet-content]')")
    layout[f"{width} transcript"] = {**page.js(CANVAS_FITS), "mode": "sheet" if sheet else "docked"}
    shot(f"width-{width}-transcript")
    if sheet:
        page.js(button("Transkript panelini kapat") + ".click(); 1")
    else:
        click("Transkript paneli")
    settle(0.6)
metrics["layout"] = layout
check("the canvas always matches the stage", all(v["fits"] and not v["scrollX"] for v in layout.values()), layout)
check("panel switches did not reload the model", data("loads") == "1", data("loads"))
viewport(1280, 800)
settle(0.8)

# ------------------------------------------------------------------ with a live test session
click("Oturumu başlat")
wait(button("Oturumu bitir"))
click("Transkript paneli")
wait("document.querySelector('[data-slot=transcript-panel] input')")
page.js("document.querySelector('[data-slot=transcript-panel] input').focus(); 1")
page.call("Input.insertText", text="görev ekle: Aracı incele")
page.key("Enter", 13, "\r")
wait("document.querySelector('[role=alertdialog]')")
settle(0.8)
theme("dark")
shot("session-approval-over-car")
check("approval is answerable over the car", page.js(_ns["APPROVAL"])["reachable"], page.js(_ns["APPROVAL"]))
check("voice dock stays clickable", page.js(_ns["OVERLAP"])["controlReachable"], page.js(_ns["OVERLAP"]))
click("İzin ver")
wait("!document.querySelector('[role=alertdialog]')")
wait("document.querySelector('[data-slot=toast]')")
drag(-180)
settle(1.2)
shot("session-active-car")
check("one session, still active", page.js("window.__sent.filter(t => t === 'session.start' || t === 'session.stop').join()") == "session.start" and has(button("Oturumu bitir")), page.js("window.__sent"))
click("Transkript paneli")
settle(0.8)

# ------------------------------------------------------------------ context loss and restore
page.js("window.__lose = document.querySelector('[data-slot=vehicle-canvas]').getContext('webgl2').getExtension('WEBGL_lose_context'); window.__lose.loseContext(); 1")
settle(0.8)
check("context loss is announced", has("[...document.querySelectorAll('[data-slot=vehicle-notice]')].some(e => e.textContent.includes('duraklatıldı'))"))
shot("context-lost")
check("the session is untouched by the lost context", has(button("Oturumu bitir")))
mark = frames()
page.js("window.__lose.restoreContext(); 1")
settle(1.5)
check("context restore draws again", frames() > mark and not has("document.querySelector('[data-slot=vehicle-notice]')"), {"before": mark, "after": frames()})
shot("context-restored")


# ------------------------------------------------------------------ cost
def rotate_for(seconds: float) -> None:
    end = time.time() + seconds
    direction = 1
    while time.time() < end:
        drag(260 * direction, 0, steps=40, pause=0.012)
        direction = -direction


view("Genel")
settle(2)
sample("garage still")
page.js(
    "window.__f = []; (function loop(t) { window.__f.push([t, Number(document.querySelector('[data-slot=vehicle-canvas]').dataset.frames),"
    " Number(document.querySelector('[data-slot=vehicle-canvas]').dataset.cpuMs)]); if (window.__f.length < 4000) window.__raf = requestAnimationFrame(loop); })(performance.now()); 1"
)
sample("rotating continuously", 10.0, rotate_for)
trace = page.js("cancelAnimationFrame(window.__raf), window.__f")
# The moments a new frame had been drawn, and the time between consecutive ones.
drawn = [b for a, b in zip(trace, trace[1:], strict=False) if b[1] > a[1]]
if len(drawn) > 2:
    # Gaps above 100 ms are pauses between drags, not frames.
    gaps = sorted(g for g in (b[0] - a[0] for a, b in zip(drawn, drawn[1:], strict=False)) if g < 100)
    cpu = sorted(b[2] for b in drawn)
    metrics["frame_time_while_rotating_ms"] = {
        "frames": len(gaps),
        "median_interval": round(gaps[len(gaps) // 2], 1),
        "p95_interval": round(gaps[int(len(gaps) * 0.95)], 1),
        "median_cpu_submit": cpu[len(cpu) // 2],
        "frames_per_second_while_moving": round(1000 / gaps[len(gaps) // 2], 1),
        "p95_cpu_submit": cpu[int(len(cpu) * 0.95)],
    }
nav("Görevler")
settle(2)
sample("another page (garage hidden)")
nav("Garaj")

# ------------------------------------------------------------------ errors and a missing model stay contained
glb, json_file = MODEL_DIR / "vehicle.glb", MODEL_DIR / "vehicle.json"
backup = MODEL_DIR / "vehicle.glb.keep"
shutil.copy2(glb, backup)
try:
    click("Oturumu bitir")
    glb.write_bytes(b"not a model at all, just bytes for the error case")
    page.call("Page.reload")
    check("a broken model shows an error", wait_phase("error", "ready", "missing") == "error", phase())
    settle(0.8)
    theme("light")
    shot("error-model")
    check("the failed scene leaves no canvas behind", not has("document.querySelector('[data-slot=vehicle-canvas]')"))
    wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
    _ns["answer_emotion_question"]()
    click("Oturumu başlat")
    wait(button("Oturumu bitir"))
    check("a session still starts with a broken model", has(button("Oturumu bitir")))
    shutil.copy2(backup, glb)
    click("Yeniden dene")
    check("retry loads the repaired model", wait_phase("ready", "error", "missing") == "ready", phase())
    check("and the session survived the retry", has(button("Oturumu bitir")))
    click("Oturumu bitir")

    glb.unlink()
    hidden_json = MODEL_DIR / "vehicle.json.keep"
    json_file.rename(hidden_json)
    page.call("Page.reload")
    check("no model is a normal state", wait_phase("missing", "ready", "error") == "missing", phase())
    settle(0.8)
    shot("missing-model")
    sample("no model loaded (baseline)", 5.0)
    hidden_json.rename(json_file)
finally:
    shutil.copy2(backup, glb)
    backup.unlink()
    if (MODEL_DIR / "vehicle.json.keep").exists():
        (MODEL_DIR / "vehicle.json.keep").rename(json_file)

# ------------------------------------------------------------------ the loading state (host answer held)
page.call("Fetch.enable", patterns=[{"urlPattern": "*vehicle_model*"}])
page.seq += 1
page.ws.send(json.dumps({"id": page.seq, "method": "Page.reload", "params": {}}))
held = None
seen: list[str] = []
deadline = time.time() + 30
while held is None and time.time() < deadline:
    try:
        message = json.loads(page.ws.recv(timeout=max(0.1, deadline - time.time())))
    except TimeoutError:
        break
    if message.get("method") == "Fetch.requestPaused":
        url = message["params"]["request"]["url"]
        seen.append(url[:80])
        if "vehicle_model" in url:
            held = message["params"]["requestId"]
        else:
            page.seq += 1
            page.ws.send(json.dumps({"id": page.seq, "method": "Fetch.continueRequest", "params": {"requestId": message["params"]["requestId"]}}))
metrics["loading_probe_requests"] = seen
if held is None:
    metrics["loading_probe_phase"] = phase()
if held:
    time.sleep(0.8)
    theme("light")
    metrics["loading_state_captured"] = has("document.querySelector('[data-slot=vehicle-loading]')")
    shot("loading")
    page.call("Fetch.continueRequest", requestId=held)
page.call("Fetch.disable")
check("a loading state is shown while the model arrives", metrics.get("loading_state_captured"), held)
check("and the model then appears", wait_phase("ready", "error", "missing") == "ready", phase())

check("no CSP violation with the real model", page.js("window.__v") == [], page.js("window.__v"))

(OUT / "vehicle.json").write_text(json.dumps({"checks": results, "metrics": metrics}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"{len(results) - len(failures)}/{len(results)} checks passed")
for name in failures:
    print("FAIL", name, json.dumps(results[name]["detail"], ensure_ascii=False)[:300])
print(json.dumps({k: v for k, v in metrics.items() if k != "layout"}, indent=1, ensure_ascii=False))
sys.exit(1 if failures else 0)
