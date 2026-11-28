"""Vehicle control in the packaged app: real parts of the real model move, and what it costs.

Preconditions as for ui_vehicle.py (TEST-identifier build, debug port, LOCAL model in that
profile) and ffmpeg on PATH for the recording:
    $env:RELAY_TEST_EXE = <full path of that relay-desktop.exe>
    uv run --project services/relay-runtime python scripts/windows/ui_control.py <out-dir> <vehicle-dir>

The pose is read from the scene's own counters AND checked against the screen: screenshots before
and after are compared pixel by pixel, including on which side of the picture the change is.
Screenshots and the recording show the model: they must stay out of git. The microphone is never
opened; the voice session is the scripted test provider.
"""

from __future__ import annotations

import base64
import ctypes
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from ui_isolate import isolate  # noqa: E402

_lib = (HERE / "ui_vehicle.py").read_text(encoding="utf-8")
_v: dict[str, Any] = {"__name__": "vehicle_lib", "__file__": str(HERE / "ui_vehicle.py")}
exec(compile(_lib[: _lib.index("# ------------------------------------------------------------------ set up")], "ui_vehicle.py", "exec"), _v)  # noqa: S102
page, viewport, click, nav, wait, has, button, theme = (_v[k] for k in ("page", "viewport", "click", "nav", "wait", "has", "button", "theme"))
data, frames, wait_phase, phase, settle, drag, view, sample, tree, window, shot = (
    _v[k] for k in ("data", "frames", "wait_phase", "phase", "settle", "drag", "view", "sample", "tree", "window", "shot")
)
_ns = _v["_ns"]
OUT: Path = _v["OUT"]

results: dict[str, Any] = _v["results"]
metrics: dict[str, Any] = _v["metrics"]
failures: list[str] = _v["failures"]
check = _v["check"]

CANVAS = "document.querySelector('[data-slot=vehicle-canvas]')"


class _LastInput(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]


def idle_seconds() -> float:
    """Since the last REAL mouse or keyboard input on this machine (scripted input does not count)."""
    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return (ctypes.windll.kernel32.GetTickCount() - info.tick) / 1000


_started = time.time()
_plain_check = check
touched: list[str] = []


def check(name: str, ok: Any, detail: Any = None) -> None:  # noqa: F811
    """Also notes whether somebody used the machine while the run was going on."""
    idle = idle_seconds()
    if idle < time.time() - _started and idle < 15:
        touched.append(name)
    _plain_check(name, ok, detail if ok else {"detail": detail, "seconds_since_real_input": round(idle, 1)})
DOOR_L, DOOR_R, HOOD = "door.front_left", "door.front_right", "hood"


def pose() -> dict[str, float]:
    return {k: float(v) for k, v in (item.split("=") for item in data("pose").split())}


def lights() -> list[str]:
    return data("lights").split()


def press(label: str) -> None:
    """A button in the control panel, by its accessible name or text."""
    found = page.js(
        f"(() => {{ const b = [...document.querySelectorAll('[data-slot=vehicle-controls] button')]"
        f".find(e => (e.getAttribute('aria-label') ?? e.textContent.trim()) === {json.dumps(label)});"
        " if (!b) return false; b.click(); return true; })()"
    )
    if not found:
        raise RuntimeError(f"no control named {label}")


def switch(light: str) -> None:
    page.js(f"document.querySelector('[data-slot=vehicle-light][data-light=\"{light}\"] [role=switch]').click(); 1")


def slider_keys(part: str, *keys: str) -> None:
    """Real key events on the focused slider thumb."""
    codes = {"ArrowRight": 39, "ArrowLeft": 37, "End": 35, "Home": 36}
    page.js(f"document.querySelector('[data-slot=vehicle-opening][data-part=\"{part}\"] [role=slider]').focus(); 1")
    for key in keys:
        page.key(key, codes[key])


def toggle_panel() -> None:
    page.js("document.querySelector('[data-slot=vehicle-controls-toggle]').click(); 1")
    time.sleep(0.8)


def still(limit: float = 6.0) -> float:
    """Wait until two readings 0.4 s apart show no new frame; returns the seconds it took."""
    started = time.time()
    previous = frames()
    while time.time() - started < limit:
        time.sleep(0.4)
        current = frames()
        if current == previous:
            break
        previous = current
    return round(time.time() - started, 2)


def record_pose() -> None:
    page.js(
        f"window.__pose = []; window.__watch?.disconnect(); window.__watch = new MutationObserver(() => window.__pose.push([performance.now(), {CANVAS}.dataset.pose]));"
        f" window.__watch.observe({CANVAS}, {{attributes: true, attributeFilter: ['data-pose']}}); 1"
    )


def trace(part: str) -> list[tuple[float, float]]:
    rows = page.js("window.__pose")
    return [(t, float(dict(item.split("=") for item in text.split())[part])) for t, text in rows]


# ------------------------------------------------------------------ what the screen shows
def grab(name: str) -> None:
    """Keep the canvas' current pixels in the page under `name`."""
    time.sleep(0.15)
    box = page.js(f"(() => {{ const r = {CANVAS}.getBoundingClientRect(); return {{x: r.x, y: r.y, width: r.width, height: r.height}}; }})()")
    png = page.call("Page.captureScreenshot", format="png", clip={**box, "scale": 1})["data"]
    page.js(
        f"(async () => {{ const bytes = Uint8Array.from(atob('{png}'), c => c.charCodeAt(0));"
        " const bitmap = await createImageBitmap(new Blob([bytes], {type: 'image/png'}));"
        " const surface = new OffscreenCanvas(bitmap.width, bitmap.height); const g = surface.getContext('2d'); g.drawImage(bitmap, 0, 0);"
        f" (window.__shots ??= {{}})['{name}'] = g.getImageData(0, 0, bitmap.width, bitmap.height); return 1; }})()"
    )


def difference(a: str, b: str) -> dict[str, float]:
    """Share of changed pixels, and the share of those in the right half of the picture."""
    return page.js(
        f"(() => {{ const a = window.__shots['{a}'], b = window.__shots['{b}']; if (a.width !== b.width || a.height !== b.height) return {{changed: 1, right: 0.5}};"
        " let changed = 0, right = 0; for (let i = 0; i < a.data.length; i += 4) {"
        " if (Math.max(Math.abs(a.data[i]-b.data[i]), Math.abs(a.data[i+1]-b.data[i+1]), Math.abs(a.data[i+2]-b.data[i+2])) > 24) {"
        " changed += 1; if ((i / 4) % a.width >= a.width / 2) right += 1; } }"
        " return {changed: +(changed / (a.data.length / 4)).toFixed(4), right: changed ? +(right / changed).toFixed(3) : 0}; })()"
    )


# ------------------------------------------------------------------ set up
page.call("Page.enable")
page.call(
    "Page.addScriptToEvaluateOnNewDocument",
    source=(
        "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective+' '+(e.blockedURI||'')));"
        "window.__sent=[];const s=WebSocket.prototype.send;WebSocket.prototype.send=function(d){"
        "if(typeof d==='string'){const m=/\"type\":\\s*\"(session\\.[a-z_]+)\"/.exec(d);if(m)window.__sent.push(m[1]);}return s.call(this,d);};"
        # Every click, press and key, so an unexpected state can be traced to what caused it
        # (a real click on the test window looks different from the script's: isTrusted).
        "window.__log=[];for(const type of ['click','pointerdown','keydown'])addEventListener(type,e=>{"
        "const el=e.target.closest?.('button,[role=slider],[role=switch]')??e.target;"
        "window.__log.push([Math.round(performance.now()),type,e.isTrusted,(el.getAttribute?.('aria-label')??el.textContent??'').trim().slice(0,30),e.key??'']);"
        "if(window.__log.length>300)window.__log.shift();},true);"
    ),
)
page.call("Emulation.setEmulatedMedia", features=[])
viewport(1280, 800)
page.js("localStorage.clear(); 1")
page.call("Page.reload")
wait("document.querySelector('.onboarding')")
time.sleep(0.4)
click("Atla")
wait("document.querySelector('input[type=password]')")
page.js("document.querySelector('[data-page=sub] .btn-ghost').click(); 1")
wait("[...document.querySelectorAll('article')].some(a => /fake/i.test(a.textContent))", 40)
page.js("[...document.querySelectorAll('article')].find(a => /fake/i.test(a.textContent)).querySelector('.btn-primary').click(); 1")
_ns["answer_emotion_question"]()
check("the real model loads", wait_phase("ready", "error", "missing") == "ready", phase())
wait(f"Number({CANVAS}?.dataset.frames ?? 0) > 0")
_window = window()
check("the test window takes no mouse or keyboard input from the machine", _window and isolate(_window))
settle()
theme("dark")
check("the panel is closed at first (layout unchanged)", not has("document.querySelector('[data-slot=vehicle-controls]')"))
check("everything starts closed and off", set(pose().values()) == {0.0} and not lights(), {"pose": pose(), "lights": lights()})
toggle_panel()

# ------------------------------------------------------------------ only what the model has
shown = page.js(
    "({openings: [...document.querySelectorAll('[data-slot=vehicle-opening]')].map(e => e.dataset.part),"
    " lights: [...document.querySelectorAll('[data-slot=vehicle-light]')].map(e => e.dataset.light),"
    " missing: document.querySelector('[data-slot=vehicle-unsupported]')?.textContent ?? ''})"
)
check("the panel lists the two doors and the front lid", shown["openings"] == [DOOR_L, DOOR_R, HOOD], shown["openings"])
check("and the lamps the model has", shown["lights"] == ["headlights.low", "indicator.left", "indicator.right", "hazard"], shown["lights"])
check("and says what it lacks", all(word in shown["missing"] for word in ("camlar", "bagaj", "uzun far", "iç aydınlatma")), shown["missing"])

COVER = (
    f"(() => {{ const a = {CANVAS}.getBoundingClientRect(), b = document.querySelector('[data-slot=vehicle-controls]').getBoundingClientRect();"
    " return {canvas: [Math.round(a.width), Math.round(a.height)], panel: [Math.round(b.width), Math.round(b.height)],"
    " side: b.left >= a.right - 1 ? 'beside' : b.top >= a.bottom - 1 ? 'below' : 'OVER',"
    " scrollX: document.documentElement.scrollWidth > innerWidth}; })()"
)
check("the panel does not cover the car", page.js(COVER)["side"] != "OVER", page.js(COVER))

# ------------------------------------------------------------------ doors, independently and together
view("Ön")
still()
grab("closed-front")
record_pose()
press("Sürücü kapısı: aç")
time.sleep(0.25)
middle = pose()
mid_label = page.js(f"document.querySelector('[data-slot=vehicle-opening][data-part=\"{DOOR_L}\"] [data-slot=vehicle-opening-value]').textContent")
metrics["door_open_seconds"] = round(0.25 + still(), 2)
rows = trace(DOOR_L)
steps = [b[1] - a[1] for a, b in zip(rows, rows[1:], strict=False)]
check("the driver door passes through intermediate positions", 5 < middle[DOOR_L] < 95, middle)
check("the panel shows actual and target while moving", "→ %100" in mid_label, mid_label)
check("the movement is smooth (no step above 8 %)", steps and min(steps) >= -0.01 and max(steps) < 8, {"frames": len(rows), "largest": max(steps, default=0)})
check("only the driver door opened", pose() == {DOOR_L: 100.0, DOOR_R: 0.0, HOOD: 0.0}, pose())
grab("driver-front")
seen = difference("closed-front", "driver-front")
check("the driver door visibly moves on the car's left (right of the picture)", seen["changed"] > 0.01 and seen["right"] > 0.9, seen)
shot("door-driver-front")

press("Sürücü kapısı: kapat")
still()
grab("reclosed-front")
back = difference("closed-front", "reclosed-front")
check("closed again, the picture is as before (nothing left displaced)", back["changed"] < 0.002, back)
press("Yolcu kapısı: aç")
still()
grab("passenger-front")
seen = difference("closed-front", "passenger-front")
check("the passenger door visibly moves on the other side", pose()[DOOR_R] == 100 and pose()[DOOR_L] == 0 and seen["changed"] > 0.01 and seen["right"] < 0.1, seen)
shot("door-passenger-front")
press("Yolcu kapısı: kapat")
still()

record_pose()
press("Tüm kapıları aç")
still()
left, right = trace(DOOR_L), trace(DOOR_R)
check("both doors move at the same time", len(left) > 10 and max(abs(a[1] - b[1]) for a, b in zip(left, right, strict=True)) < 0.2, {"frames": len(left)})
grab("both-front")
seen = difference("closed-front", "both-front")
check("both sides change on screen", seen["changed"] > 0.02 and 0.35 < seen["right"] < 0.65, seen)
shot("doors-both-front")
for label in ("Genel", "Sol", "Sağ", "Arka"):
    view(label)
    still()
    shot(f"doors-both-{label}")

mark = frames()
press("Tüm kapıları aç")
time.sleep(1.0)
check("repeating the same command draws nothing", frames() == mark, {"before": mark, "after": frames()})
press("Tüm kapıları kapat")
still()

# ------------------------------------------------------------------ reverse mid-way
view("Genel")
still()
record_pose()
press("Sürücü kapısı: aç")
time.sleep(0.3)
turned_at = pose()[DOOR_L]
press("Sürücü kapısı: kapat")
still()
rows = trace(DOOR_L)
jumps = [abs(b[1] - a[1]) for a, b in zip(rows, rows[1:], strict=False)]
peak = max(v for _, v in rows)
check("reversing mid-way turns round without a jump", 5 < turned_at < 95 and max(jumps) < 8 and peak < 100, {"turned_at": turned_at, "peak": peak, "largest": max(jumps)})
check("and ends closed, state consistent with the drawing", pose()[DOOR_L] == 0 and page.js(f"document.querySelector('[data-slot=vehicle-opening][data-part=\"{DOOR_L}\"] [data-slot=vehicle-opening-value]').textContent") == "Kapalı", pose())

# ------------------------------------------------------------------ percentages, from the keyboard
view("Ön")  # the passenger door is on the far side in the overview
still()
slider_keys(DOOR_R, *["ArrowRight"] * 10)
still()
check("ten arrow presses open the passenger door half way", pose()[DOOR_R] == 50, pose())
grab("half")
shot("door-passenger-half")
slider_keys(DOOR_R, "End")
still()
grab("full")
check("100 % differs visibly from 50 %", pose()[DOOR_R] == 100 and difference("half", "full")["changed"] > 0.005, difference("half", "full"))
slider_keys(DOOR_R, "Home")
still()
check("Home closes it", pose()[DOOR_R] == 0, pose())
for percent, keys in ((25, 5), (75, 15)):
    slider_keys(HOOD, "Home", *["ArrowRight"] * keys)
    still()
    check(f"front lid at {percent} %", pose()[HOOD] == percent, pose())
slider_keys(HOOD, "Home")
still()

# ------------------------------------------------------------------ front lid
view("Sol")
still()
grab("closed-left")
press("Ön kapak: aç")
still()
grab("lid-left")
check("the front lid visibly opens, doors stay", pose() == {DOOR_L: 0.0, DOOR_R: 0.0, HOOD: 100.0} and difference("closed-left", "lid-left")["changed"] > 0.005, difference("closed-left", "lid-left"))
shot("front-lid-left")
view("Genel")
still()
shot("front-lid-overview")
view("Ön")
still()
shot("front-lid-front")
press("Ön kapak: kapat")
still()

# ------------------------------------------------------------------ lamps
for appearance in ("dark", "light"):
    theme(appearance)
    view("Ön")
    still()
    grab("lamps-off")
    shot(f"lamps-off-{appearance}")
    switch("headlights.low")
    still()
    grab("lamps-on")
    seen = difference("lamps-off", "lamps-on")
    check(f"headlights change what is on screen ({appearance})", "headlights.low" in lights() and seen["changed"] > 0.001, seen)
    shot(f"headlights-front-{appearance}")
    view("Genel")
    still()
    shot(f"headlights-overview-{appearance}")
    view("Arka")
    still()
    shot(f"headlights-rear-{appearance}")
    view("Ön")
    still()
    switch("headlights.low")
    still()
    grab("lamps-after")
    check(f"switched off, the lamps are as before ({appearance})", not lights() and difference("lamps-off", "lamps-after")["changed"] < 0.001, difference("lamps-off", "lamps-after"))
theme("dark")

# ------------------------------------------------------------------ indicators blink on a timer, and only then
view("Arka")
still()
switch("hazard")
time.sleep(0.6)
mark = frames()
time.sleep(4)
rate = round((frames() - mark) / 4, 1)
metrics["frames_per_second_hazard_blinking"] = rate
check("hazard lights draw a few frames a second, not a running loop", 1.5 < rate < 5, rate)
seen = []
for _ in range(8):
    grab(f"blink{len(seen)}")
    seen.append(difference("blink0", f"blink{len(seen)}")["changed"])
    time.sleep(0.23)
check("the indicators go on and off", max(seen) > 0.0003, seen)
shot("hazard")
nav("Görevler")
time.sleep(0.8)
page.js(f"window.__canvas = {CANVAS}; 1")
mark = int(page.js("window.__canvas.dataset.frames"))
time.sleep(2)
check("no blinking frames while the garage is hidden", int(page.js("window.__canvas.dataset.frames")) == mark)
nav("Garaj")
time.sleep(0.8)
check("the hazard switch is still on after returning", "hazard" in lights())
switch("hazard")
still()
mark = frames()
time.sleep(2)
check("switched off, drawing stops", frames() == mark and not lights())

# ------------------------------------------------------------------ reset
press("Tüm kapıları aç")
press("Ön kapak: aç")
switch("headlights.low")
view("Arka")
still()
press("Başlangıca döndür")
still()
check("reset closes everything, switches off and returns the camera", set(pose().values()) == {0.0} and not lights() and data("view") == "overview", {"pose": pose(), "lights": lights(), "view": data("view")})
drag(120)
still()
check("turning by hand unselects the named view", not has("document.querySelector('[data-slot=vehicle-views] button[aria-pressed=true]')"))
view("Genel")
still()

# ------------------------------------------------------------------ pages, transcript, sidebar
slider_keys(DOOR_L, *["ArrowRight"] * 14)
switch("headlights.low")
still()
kept = (pose(), lights(), data("camera"))
page.js(f"window.__canvas = {CANVAS}; 1")
for name in ("Görevler", "Konuşmalar", "Etkinlik", "Ayarlar", "Garaj"):
    nav(name)
    time.sleep(0.3)
still()
check("state survives every page", (pose(), lights(), data("camera")) == kept and page.js(f"window.__canvas === {CANVAS}"), {"before": kept, "after": (pose(), lights(), data("camera"))})
check("the panel is still open", has("document.querySelector('[data-slot=vehicle-controls]')"))
press("Ön kapak: aç")
time.sleep(0.15)
nav("Görevler")
time.sleep(0.5)
nav("Garaj")
time.sleep(0.5)
check(
    "leaving mid-movement: the part is at its target on return",
    pose()[HOOD] == 100 and pose()[DOOR_L] == 70,
    {"pose": pose(), "lights": lights(), "loads": data("loads"), "log": page.js("window.__log.slice(-10)")},
)
click("Transkript paneli")
still()
check("state survives the transcript panel", pose()[DOOR_L] == 70 and pose()[HOOD] == 100, pose())
shot("transcript-open")
if has("document.querySelector('[data-slot=sheet-content]')"):
    page.js(button("Transkript panelini kapat") + ".click(); 1")
else:
    click("Transkript paneli")
still()
page.key_ctrl_b()
still()
check("state survives the sidebar", pose()[DOOR_L] == 70 and pose()[HOOD] == 100, pose())
page.key_ctrl_b()
still()
check("no reload through all of it", data("loads") == "1", data("loads"))

layout: dict[str, Any] = {}
for width, height in ((960, 640), (1024, 700), (1280, 800), (1366, 768), (1920, 1040), (960, 540)):
    viewport(width, height)
    still()
    key = f"{width}x{height}"
    layout[key] = page.js(COVER)
    theme("light" if width % 2 == 0 else "dark")
    time.sleep(0.4)
    shot(f"panel-{key}")
    click("Transkript paneli")
    time.sleep(1.0)
    if has("document.querySelector('[data-slot=sheet-content]')"):
        page.js(button("Transkript panelini kapat") + ".click(); 1")
    else:
        layout[f"{key} transcript"] = page.js(COVER)
        shot(f"panel-{key}-transcript")
        click("Transkript paneli")
    time.sleep(0.6)
metrics["layout"] = layout
check("at every size the panel stays off the car and nothing scrolls sideways", all(v["side"] != "OVER" and not v["scrollX"] and v["canvas"][0] > 150 and v["canvas"][1] > 80 for v in layout.values()), layout)
check("dock and sliders stay usable at the smallest size", page.js(_ns["OVERLAP"])["controlReachable"], page.js(_ns["OVERLAP"]))
viewport(1280, 800)
theme("dark")
still()
press("Başlangıca döndür")
still()

# ------------------------------------------------------------------ hidden window, reduced motion
hwnd = window()
if hwnd:
    page.js("window.__w = []; addEventListener('relay:window', (e) => window.__w.push(e.detail.minimised)); 1")
    ctypes.windll.user32.ShowWindow(hwnd, 6)
    time.sleep(1.5)
    iconic = bool(ctypes.windll.user32.IsIconic(hwnd))
    mark = frames()
    press("Tüm kapıları aç")
    switch("hazard")
    time.sleep(2)
    # If somebody brings the window back meanwhile it is not minimised any more: record that too.
    state = {"minimised_at_start": iconic, "minimised_at_end": bool(ctypes.windll.user32.IsIconic(hwnd)), "host_reported": page.js("window.__w")}
    check("minimised: a command is accepted and nothing is drawn", frames() == mark, {"before": mark, "after": frames(), **state})
    ctypes.windll.user32.ShowWindow(hwnd, 9)
    time.sleep(1.5)
    check("restored: the doors are open at once", pose()[DOOR_L] == 100 and pose()[DOOR_R] == 100 and frames() > mark, pose())
    switch("hazard")
    press("Başlangıca döndür")
    still()
else:
    check("window found for the minimise test", False)

page.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
record_pose()
press("Sürücü kapısı: aç")
time.sleep(0.8)
check("reduced motion: the door is at its target without intermediate frames", {v for _, v in trace(DOOR_L)} == {100.0}, trace(DOOR_L)[:5])
switch("hazard")
time.sleep(0.5)
mark = frames()
time.sleep(2)
check("reduced motion: indicators are steady, no drawing", frames() == mark and "hazard" in lights())
press("Başlangıca döndür")
page.call("Emulation.setEmulatedMedia", features=[])
still()

# ------------------------------------------------------------------ during a live test session
click("Oturumu başlat")
wait(button("Oturumu bitir"))
click("Transkript paneli")
wait("document.querySelector('[data-slot=transcript-panel] input')")
page.js("document.querySelector('[data-slot=transcript-panel] input').focus(); 1")
page.call("Input.insertText", text="görev ekle: Kapıları denetle")
page.key("Enter", 13, "\r")
wait("document.querySelector('[role=alertdialog]')")
press("Tüm kapıları aç")
switch("headlights.low")
still()
check("parts move while an approval is pending, and it stays answerable", pose()[DOOR_L] == 100 and page.js(_ns["APPROVAL"])["reachable"], page.js(_ns["APPROVAL"]))
check("the car command asked for no approval of its own", page.js("document.querySelectorAll('[role=alertdialog]').length") == 1)
shot("session-approval-doors-open")
click("İzin ver")
wait("!document.querySelector('[role=alertdialog]')")
for _ in range(5):
    press("Tüm kapıları kapat")
    time.sleep(0.2)
    press("Tüm kapıları aç")
    time.sleep(0.2)
still()
shot("session-doors-open")
check("one session, still active after the movements", page.js("window.__sent.filter(t => t === 'session.start' || t === 'session.stop').join()") == "session.start" and has(button("Oturumu bitir")), page.js("window.__sent"))
click("Transkript paneli")
click("Oturumu bitir")
press("Başlangıca döndür")
still()

# ------------------------------------------------------------------ context loss in the middle of a movement
press("Sürücü kapısı: aç")
time.sleep(0.25)
page.js(f"window.__lose = {CANVAS}.getContext('webgl2').getExtension('WEBGL_lose_context'); window.__lose.loseContext(); 1")
time.sleep(0.8)
press("Ön kapak: aç")
page.js("window.__lose.restoreContext(); 1")
time.sleep(1.5)
check("after a lost context the commanded state is drawn", pose()[DOOR_L] == 100 and pose()[HOOD] == 100, pose())
shot("context-restored-open")
press("Başlangıca döndür")
still()

# ------------------------------------------------------------------ repetition leaks nothing
before = page.js(f"({{textures: +{CANVAS}.dataset.textures, geometries: +{CANVAS}.dataset.geometries, heap: performance.memory.usedJSHeapSize}})")
switch("headlights.low")
still()
lit = page.js(f"({{textures: +{CANVAS}.dataset.textures, geometries: +{CANVAS}.dataset.geometries}})")
switch("headlights.low")
for _ in range(40):
    press("Tüm kapıları aç")
    press("Ön kapak: aç")
    switch("headlights.low")
    time.sleep(0.12)
    press("Başlangıca döndür")
    time.sleep(0.08)
still()
switch("headlights.low")
still()
after = page.js(f"({{textures: +{CANVAS}.dataset.textures, geometries: +{CANVAS}.dataset.geometries, heap: performance.memory.usedJSHeapSize}})")
switch("headlights.low")
still()
metrics["resources"] = {"before": before, "headlights_on": lit, "after_40_cycles_headlights_on": after}
check("40 cycles add no textures or geometries", after["textures"] == lit["textures"] and after["geometries"] == lit["geometries"], metrics["resources"])


# ------------------------------------------------------------------ cost
def keep_moving(commands: Any, seconds: float) -> None:
    end = time.time() + seconds
    opened = False
    while time.time() < end:
        opened = not opened
        commands(opened)
        time.sleep(0.55)


def one_door(opened: bool) -> None:
    press("Sürücü kapısı: aç" if opened else "Sürücü kapısı: kapat")


def all_parts(opened: bool) -> None:
    press("Tüm kapıları aç" if opened else "Tüm kapıları kapat")
    press("Ön kapak: aç" if opened else "Ön kapak: kapat")


def still_sample(label: str) -> None:
    """A still scene must draw nothing; if it does, say what moved and what input arrived."""
    page.js(
        "window.__input = {}; window.__cams = new Set(); window.__poses = new Set();"
        " for (const type of ['pointerdown', 'pointermove', 'wheel', 'keydown', 'resize'])"
        " addEventListener(type, window.__count ??= (e) => { window.__input[e.type] = (window.__input[e.type] ?? 0) + 1; }, true);"
        f" window.__still?.disconnect(); window.__still = new MutationObserver(() => {{ window.__cams.add({CANVAS}.dataset.camera); window.__poses.add({CANVAS}.dataset.pose); }});"
        f" window.__still.observe({CANVAS}, {{attributes: true, attributeFilter: ['data-frames']}}); 1"
    )
    mark = frames()
    sample(label)
    seen = page.js("window.__still.disconnect(), {input: window.__input, cameras: [...window.__cams].slice(0, 6), cameraCount: window.__cams.size, poses: [...window.__poses].slice(0, 4)}")
    seen["frames"] = frames() - mark
    check(f"{label}: nothing is drawn", seen["frames"] == 0, seen)


def measure_frames(label: str, during: Any, seconds: float = 10.0) -> None:
    page.js(
        f"window.__f = []; (function loop(t) {{ window.__f.push([t, Number({CANVAS}.dataset.frames), Number({CANVAS}.dataset.cpuMs), Number({CANVAS}.dataset.drawCalls), Number({CANVAS}.dataset.triangles)]);"
        " if (window.__f.length < 4000) window.__raf = requestAnimationFrame(loop); })(performance.now()); 1"
    )
    sample(label, seconds, during)
    rows = page.js("cancelAnimationFrame(window.__raf), window.__f")
    drawn = [b for a, b in zip(rows, rows[1:], strict=False) if b[1] > a[1]]
    gaps = sorted(g for g in (b[0] - a[0] for a, b in zip(drawn, drawn[1:], strict=False)) if g < 100)
    if len(gaps) < 3:
        return
    cpu = sorted(b[2] for b in drawn)
    metrics[label].update(
        {
            "median_frame_interval_ms": round(gaps[len(gaps) // 2], 1),
            "p95_frame_interval_ms": round(gaps[int(len(gaps) * 0.95)], 1),
            "median_cpu_submit_ms": cpu[len(cpu) // 2],
            "p95_cpu_submit_ms": cpu[int(len(cpu) * 0.95)],
            "max_draw_calls": max(b[3] for b in drawn),
            "max_triangles": max(b[4] for b in drawn),
        }
    )


view("Genel")
settle(2)
still_sample("still, panel open")
measure_frames("one door moving", lambda s: keep_moving(one_door, s))
press("Başlangıca döndür")
still()
measure_frames("two doors and the front lid moving", lambda s: keep_moving(all_parts, s))
press("Başlangıca döndür")
still()
switch("headlights.low")
switch("hazard")
measure_frames("three parts moving with headlights and hazard", lambda s: keep_moving(all_parts, s))
press("Başlangıca döndür")
still()
press("Tüm kapıları aç")
switch("headlights.low")
still()
still_sample("still, doors open and headlights on")
press("Başlangıca döndür")
still()


# ------------------------------------------------------------------ a short recording of the real movement
def record(name: str, steps: list[tuple[Any, float]]) -> None:
    folder = OUT / f"frames-{name}"
    folder.mkdir(exist_ok=True)
    box = page.js("(() => { const r = document.querySelector('[data-slot=vehicle-stage]').getBoundingClientRect(); return {x: r.x, y: r.y, width: Math.floor(r.width / 2) * 2, height: Math.floor(r.height / 2) * 2}; })()")
    times: list[float] = []
    for action, seconds in steps:
        action()
        end = time.time() + seconds
        while time.time() < end:
            png = page.call("Page.captureScreenshot", format="png", clip={**box, "scale": 1})["data"]
            (folder / f"{len(times):05d}.png").write_bytes(base64.b64decode(png))
            times.append(time.time())
    lines = []
    for i, stamp in enumerate(times):
        duration = (times[i + 1] - stamp) if i + 1 < len(times) else 0.1
        lines += [f"file '{i:05d}.png'", f"duration {duration:.4f}"]
    (folder / "list.txt").write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(folder / "list.txt"), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "20", str(OUT / f"{name}.mp4")],
        check=True,
    )
    metrics[f"recording {name}"] = {"captured_frames": len(times), "captured_fps": round(len(times) / (times[-1] - times[0]), 1)}
    shutil.rmtree(folder)


view("Genel")
still()
record(
    "arac-kontrol",
    [
        (lambda: None, 0.6),
        (lambda: press("Sürücü kapısı: aç"), 1.4),
        (lambda: press("Yolcu kapısı: aç"), 1.4),
        (lambda: press("Ön kapak: aç"), 1.4),
        (lambda: switch("headlights.low"), 1.0),
        (lambda: view("Ön"), 1.2),
        (lambda: press("Tüm kapıları kapat"), 0.35),
        (lambda: press("Tüm kapıları aç"), 1.2),
        (lambda: switch("hazard"), 2.2),
        (lambda: view("Sol"), 1.2),
        (lambda: press("Başlangıca döndür"), 2.0),
    ],
)

check("no CSP violation", page.js("window.__v") == [], page.js("window.__v"))
metrics["checks_made_within_15_s_of_real_user_input"] = len(touched)

(OUT / "control.json").write_text(json.dumps({"checks": results, "metrics": metrics}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"{len(results) - len(failures)}/{len(results)} checks passed")
for name in failures:
    print("FAIL", name, json.dumps(results[name]["detail"], ensure_ascii=False)[:400])
print(json.dumps({k: v for k, v in metrics.items() if k != "layout"}, indent=1, ensure_ascii=False))
sys.exit(1 if failures else 0)
