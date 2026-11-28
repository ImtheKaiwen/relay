"""Voice vehicle control end to end in the packaged app, with the FREE scripted test provider.

    typed test sentence -> runtime -> provider -> kaiwen-agent -> vehicle.command -> UI
    -> VehicleController -> the real local 3D model moves -> vehicle.result -> tool result

Preconditions as for ui_control.py (TEST identifier, debug port, LOCAL model in that profile):
    $env:RELAY_TEST_EXE = <full path of that relay-desktop.exe>
    uv run --project services/relay-runtime python scripts/windows/ui_voice.py <out-dir> <vehicle-dir>

No microphone is opened and no paid service is contacted. The scripted provider is not speech
recognition: nothing here says how a real model understands the sentences, and the times are
NOT conversation latency. Screenshots show the model and must stay out of git.
"""

from __future__ import annotations

import ctypes
import json
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from ui_isolate import isolate  # noqa: E402

# The libraries loaded below shorten sys.argv: read the model folder first.
MODEL_DIR = Path(sys.argv[2])

_lib = (HERE / "ui_control.py").read_text(encoding="utf-8")
_c: dict[str, Any] = {"__name__": "control_lib", "__file__": str(HERE / "ui_control.py")}
exec(compile(_lib[: _lib.rindex("# ------------------------------------------------------------------ set up")], "ui_control.py", "exec"), _c)  # noqa: S102
page, viewport, click, nav, wait, has, button, theme = (_c[k] for k in ("page", "viewport", "click", "nav", "wait", "has", "button", "theme"))
data, frames, wait_phase, phase, settle, window, shot, still, pose, lights, press, grab, difference, view = (
    _c[k] for k in ("data", "frames", "wait_phase", "phase", "settle", "window", "shot", "still", "pose", "lights", "press", "grab", "difference", "view")
)
CANVAS, DOOR_L, DOOR_R, HOOD = (_c[k] for k in ("CANVAS", "DOOR_L", "DOOR_R", "HOOD"))
_ns = _c["_ns"]
OUT: Path = _c["OUT"]
results: dict[str, Any] = _c["results"]
metrics: dict[str, Any] = _c["metrics"]
failures: list[str] = _c["failures"]
check = _c["_plain_check"]

# Every runtime message with its time; the auth command (it carries the token) is never kept.
SPY = (
    "window.__in=[];window.__out=[];const W=WebSocket;window.WebSocket=class extends W{"
    "constructor(...a){super(...a);this.addEventListener('message',e=>{if(typeof e.data==='string')window.__in.push([performance.now(),JSON.parse(e.data)]);});}"
    "send(d){if(typeof d==='string'){const m=JSON.parse(d);if(m.type!=='auth')window.__out.push([performance.now(),m]);}return super.send(d);}};"
    "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective+' '+(e.blockedURI||'')));"
)


def start_session() -> None:
    wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
    click("Oturumu başlat")
    wait(button("Oturumu bitir"))
    if not has("document.querySelector('[data-slot=transcript-panel] input')"):
        click("Transkript paneli")
    wait("document.querySelector('[data-slot=transcript-panel] input')")


def type_sentence(text: str) -> None:
    page.js("document.querySelector('[data-slot=transcript-panel] input, [data-slot=sheet-content] input').focus(); 1")
    page.call("Input.insertText", text=text)
    page.key("Enter", 13, "\r")


def incoming(kind: str) -> list[dict[str, Any]]:
    return page.js(f"window.__in.filter(([t, m]) => m.type === '{kind}').map(([t, m]) => ({{t, ...m.payload}}))")


def outgoing(kind: str) -> list[dict[str, Any]]:
    return page.js(f"window.__out.filter(([t, m]) => m.type === '{kind}').map(([t, m]) => ({{t, ...m.payload}}))")


def spoken() -> list[str]:
    return [e["text"] for e in incoming("transcript.final") if e["speaker"] == "assistant"]


def say(text: str, *, expect_tool: str | None = "vehicle.control", seconds: float = 8.0) -> dict[str, Any]:
    """Type one sentence and wait for the assistant's answer to it."""
    page.js("window.__in = []; window.__out = []; 1")
    type_sentence(text)
    deadline = time.time() + seconds
    while time.time() < deadline:
        done = [e for e in incoming("tool.completed") if e["tool_name"] == expect_tool]
        if spoken() and (expect_tool is None or done):
            break
        time.sleep(0.05)
    requests = incoming("vehicle.command")
    done = [e for e in incoming("tool.completed") if e["tool_name"] == expect_tool]
    time.sleep(0.15)
    # How far the transcript is from its newest line (it should follow unless the reader scrolls up).
    below = page.js("(() => { const e = document.querySelector('[data-slot=transcript-lines]'); return e ? Math.round(e.scrollHeight - e.scrollTop - e.clientHeight) : null; })()")
    metrics.setdefault("transcript_pixels_below_view", []).append([text, below])
    return {
        "commands": requests[0]["commands"] if requests else [],
        "requests": len(requests),
        "result": done[0]["public_result"] if done else {},
        "outcome": done[0]["outcome"] if done else None,
        "error": done[0]["error_code"] if done else None,
        "text": (spoken() or [""])[-1],
    }


def expect(name: str, sentence: str, ok: Any, answer: dict[str, Any]) -> None:
    check(f"{name}: “{sentence}”", ok, {"pose": pose(), "lights": lights(), "view": data("view"), "answer": answer["text"], "commands": answer["commands"], "error": answer["error"]})
    metrics.setdefault("sentences", []).append({"sentence": sentence, "commands": answer["commands"], "reply": answer["text"], "outcome": answer["outcome"], "error": answer["error"]})


def spoken_case(sentence: str, predicate: Any, name: str = "sentence") -> dict[str, Any]:
    answer = say(sentence)
    still()
    expect(name, sentence, predicate(answer), answer)
    return answer


# ------------------------------------------------------------------ set up
page.call("Page.enable")
page.call("Page.addScriptToEvaluateOnNewDocument", source=SPY)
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
hwnd = window()
check("the test window takes no mouse or keyboard input from the machine", hwnd and isolate(hwnd))
settle()
theme("dark")
start_session()
still()

# ------------------------------------------------------------------ the documented sentences, one by one
view("Ön")
still()
grab("closed-front")
answer = say("Sürücü kapısını aç.")
still()
grab("voice-driver")
seen = difference("closed-front", "voice-driver")
expect("the driver door really moves on the car's left", "Sürücü kapısını aç.", pose()[DOOR_L] == 100 and pose()[DOOR_R] == 0 and seen["changed"] > 0.01 and seen["right"] > 0.9, answer)
check("the reply does not claim a finished movement", "açılıyor" in answer["text"] and "açıldı" not in answer["text"], answer["text"])
check("the tool result reached the model as accepted, still moving", answer["result"].get("ok") is True and "still moving" in answer["result"].get("note", ""), answer["result"])
shot("voice-driver-door")

spoken_case("Yolcu kapısını yarıya kadar aç.", lambda a: pose()[DOOR_R] == 50)
spoken_case("Sağ kapıyı kapat.", lambda a: pose()[DOOR_R] == 0 and a["commands"][0]["target"] == "door.front_right")
view("Arka")  # right and left must stay the car's own, whatever the camera shows
spoken_case("Sağ kapıyı aç.", lambda a: pose()[DOOR_R] == 100 and pose()[DOOR_L] == 100, "right is the car's right from behind too")
spoken_case("İki kapıyı da kapat.", lambda a: pose()[DOOR_L] == 0 and pose()[DOOR_R] == 0)
spoken_case("İki kapıyı da aç.", lambda a: pose()[DOOR_L] == 100 and pose()[DOOR_R] == 100)
spoken_case("Sürücü kapısını yüzde otuz aç.", lambda a: pose()[DOOR_L] == 30)
answer = say("Kapıyı yüzde otuz aç.", expect_tool=None)
still()
expect("an ambiguous door is asked about and nothing moves", "Kapıyı yüzde otuz aç.", "Hangi kapı" in answer["text"] and answer["requests"] == 0 and pose()[DOOR_L] == 30, answer)
spoken_case("Ön kapağı aç.", lambda a: pose()[HOOD] == 100)
spoken_case("Farları yak.", lambda a: "headlights.low" in lights())
shot("voice-headlights")
spoken_case("Farları söndür.", lambda a: "headlights.low" not in lights())
spoken_case("Dörtlüleri aç.", lambda a: "hazard" in lights())
spoken_case("Dörtlüleri kapat.", lambda a: "hazard" not in lights())
spoken_case("Sol sinyali yak.", lambda a: "indicator.left" in lights())
spoken_case("Sağ sinyali yak.", lambda a: "indicator.right" in lights() and "indicator.left" not in lights())
spoken_case("Sağ sinyali kapat.", lambda a: not lights())
spoken_case("Aracı önden göster.", lambda a: data("view") == "front")
spoken_case("Arkadan göster.", lambda a: data("view") == "rear")
spoken_case("Her şeyi eski haline getir.", lambda a: set(pose().values()) == {0.0} and not lights() and data("view") == "overview")
spoken_case("Camları yarıya kadar indir.", lambda a: a["error"] == "VEHICLE_UNSUPPORTED" and "desteklenmiyor" in a["text"] and set(pose().values()) == {0.0})
spoken_case("Bagajı aç.", lambda a: a["error"] == "VEHICLE_UNSUPPORTED" and "Bagaj bu modelde desteklenmiyor" in a["text"])
spoken_case(
    "İki kapıyı aç, farları yak ve aracı önden göster.",
    lambda a: a["requests"] == 1 and len(a["commands"]) == 3 and pose()[DOOR_L] == 100 and pose()[DOOR_R] == 100 and "headlights.low" in lights() and data("view") == "front",
    "several actions in one request",
)
shot("voice-multi")
spoken_case("Sol kapıyı kapatırken sağ kapıyı aç.", lambda a: pose()[DOOR_L] == 0 and pose()[DOOR_R] == 100)
spoken_case("Farları kapat ve dörtlüleri aç.", lambda a: lights() == ["hazard"])
answer = say("Araç durumu", expect_tool="vehicle.status")
state = answer["result"].get("state", {})
check(
    "the status tool reports what is really on screen",
    state.get("openings", {}).get(DOOR_R, {}).get("current") == 100 and state.get("lights", {}).get("hazard") is True and "trunk" not in state.get("openings", {}),
    state,
)
spoken_case("Her şeyi eski haline getir.", lambda a: set(pose().values()) == {0.0} and not lights())

# ------------------------------------------------------------------ reverse during the animation, rapid commands
page.js(f"window.__pose = []; window.__watch = new MutationObserver(() => window.__pose.push(parseFloat({CANVAS}.dataset.pose.split('=')[1]))); window.__watch.observe({CANVAS}, {{attributes: true, attributeFilter: ['data-pose']}}); 1")
page.js("window.__in = []; window.__out = []; 1")
type_sentence("Sürücü kapısını aç.")
time.sleep(0.35)
turned_at = pose()[DOOR_L]
type_sentence("Sürücü kapısını kapat.")
time.sleep(0.5)
still()
trace = page.js("window.__watch.disconnect(), window.__pose")
jumps = [abs(b - a) for a, b in zip(trace, trace[1:], strict=False)]
check("a reverse command mid-movement turns round smoothly", 2 < turned_at < 98 and max(jumps, default=100) < 8 and pose()[DOOR_L] == 0, {"turned_at": turned_at, "largest_step": max(jumps, default=None), "end": pose()[DOOR_L]})

page.js("window.__in = []; window.__out = []; 1")
for sentence in ("Farları yak.", "Sürücü kapısını aç.", "Sürücü kapısını kapat.", "Dörtlüleri aç.", "Yolcu kapısını yarıya kadar aç."):
    type_sentence(sentence)
wait("window.__in.filter(([t, m]) => m.type === 'tool.completed').length >= 5", 20)
time.sleep(0.5)
still()
order = [e["commands"][0] for e in incoming("vehicle.command")]
check("rapid commands are applied once each, in order", len(order) == 5 and pose()[DOOR_L] == 0 and pose()[DOOR_R] == 50 and set(lights()) == {"headlights.low", "hazard"}, {"order": order, "pose": pose()})
say("Her şeyi eski haline getir.")
still()

# ------------------------------------------------------------------ manual panel and voice share one state
page.js("document.querySelector('[data-slot=vehicle-controls-toggle]').click(); 1")
time.sleep(0.8)
before_press = {"pose": pose(), "log": len(page.js("window.__in"))}
press("Ön kapak: aç")
still()
after_press = pose()
page.js("window.__keep = window.__in.slice(); 1")
late = [m for _, m in page.js("window.__keep") if m["type"] == "vehicle.command"]
say("Farları yak.")
still()
check(
    "a manual change survives a voice command",
    pose()[HOOD] == 100 and lights() == ["headlights.low"],
    {"before_press": before_press, "after_press": after_press, "end": pose(), "lights": lights(), "commands_before": [m["payload"]["commands"] for m in late][-3:], "now": [e["commands"] for e in incoming("vehicle.command")]},
)
say("Ön kapağı kapat.")
still()
label = page.js("document.querySelector('[data-slot=vehicle-opening][data-part=hood] [data-slot=vehicle-opening-value]').textContent")
check("the panel shows what the voice command did", label == "Kapalı" and pose()[HOOD] == 0, label)
shot("voice-with-panel")
say("Her şeyi eski haline getir.")
page.js("document.querySelector('[data-slot=vehicle-controls-toggle]').click(); 1")
still()

# ------------------------------------------------------------------ hidden page, minimised window, lost context
nav("Görevler")
time.sleep(0.6)
page.js(f"window.__canvas = {CANVAS}; 1")
mark = int(page.js("window.__canvas.dataset.frames"))
answer = say("Sürücü kapısını aç.")
hidden_frames = int(page.js("window.__canvas.dataset.frames")) - mark
check("hidden garage: accepted, reported as not on screen, nothing drawn", answer["result"].get("state", {}).get("visible") is False and hidden_frames == 0, {"drawn": hidden_frames, "result": answer["result"]})
nav("Garaj")
time.sleep(0.8)
still()
check("and the door is open on return", pose()[DOOR_L] == 100, pose())

user32 = ctypes.windll.user32
minimise: list[dict[str, Any]] = []
for attempt in range(6):
    say("Her şeyi eski haline getir.")
    still()
    user32.ShowWindow(hwnd, 6)
    time.sleep(1.2)
    mark = frames()
    answer = say("İki kapıyı da aç.")
    time.sleep(1.0)
    minimise.append(
        {
            "drawn": frames() - mark,
            "suspended": data("suspended"),
            "iconic": bool(user32.IsIconic(hwnd)),
            "visible_reported": answer["result"].get("state", {}).get("visible"),
        }
    )
    user32.ShowWindow(hwnd, 9)
    time.sleep(1.2)
metrics["minimise"] = minimise
check("minimised (6 times): command applied, reported not visible, nothing drawn", all(m["iconic"] and m["drawn"] == 0 and m["visible_reported"] is False and "minimised" in m["suspended"] for m in minimise), minimise)
still()
check("restored: the doors are open", pose()[DOOR_L] == 100 and pose()[DOOR_R] == 100 and data("suspended") == "", {"pose": pose(), "suspended": data("suspended")})
say("Her şeyi eski haline getir.")
still()

page.js(f"window.__lose = {CANVAS}.getContext('webgl2').getExtension('WEBGL_lose_context'); window.__lose.loseContext(); 1")
time.sleep(0.8)
answer = say("Ön kapağı aç.")
check("lost graphics context: accepted and reported as not on screen", answer["result"].get("state", {}).get("visible") is False, answer["result"])
page.js("window.__lose.restoreContext(); 1")
time.sleep(1.5)
check("drawn after the context returns", pose()[HOOD] == 100, pose())
say("Her şeyi eski haline getir.")
still()

# ------------------------------------------------------------------ approvals keep their own rules
page.js("window.__in = []; window.__out = []; 1")
type_sentence("görev ekle: Lastikleri denetle")
wait("document.querySelector('[role=alertdialog]')")
settle(0.5)
before = (pose(), lights())
type_sentence("Farları yak.")
wait("window.__in.some(([t, m]) => m.type === 'tool.completed' && m.payload.tool_name === 'vehicle.control')", 8)
time.sleep(0.6)
done = [e for e in incoming("tool.completed") if e["tool_name"] == "vehicle.control"]
check(
    "while an approval waits, a voice change is refused as busy and nothing changes",
    done and done[0]["error_code"] == "VEHICLE_BUSY" and not incoming("vehicle.command") and (pose(), lights()) == before and "onayı" in spoken()[-1],
    {"done": done, "spoken": spoken()},
)
check("the approval is still on screen, answerable", has("document.querySelector('[role=alertdialog]')") and page.js(_ns["APPROVAL"])["reachable"])
shot("voice-busy-approval")
click("İzin ver")
wait("!document.querySelector('[role=alertdialog]')")
wait("window.__in.some(([t, m]) => m.type === 'tool.completed' && m.payload.tool_name === 'tasks.add' && m.payload.outcome === 'succeeded')", 8)
check("the task approval flow still works", True)
spoken_case("Farları yak.", lambda a: "headlights.low" in lights(), "after the approval the same sentence works")
say("Her şeyi eski haline getir.")
still()


# ------------------------------------------------------------------ latency of the local pipeline
def measure(sentence: str, rounds: dict[str, list[float]]) -> None:
    page.js(
        f"window.__in = []; window.__out = []; window.__moves = []; window.__watch?.disconnect(); window.__watch = new MutationObserver(() => window.__moves.push([performance.now(), {CANVAS}.dataset.pose, {CANVAS}.dataset.lights]));"
        f" window.__watch.observe({CANVAS}, {{attributes: true, attributeFilter: ['data-frames']}}); 1"
    )
    before = (data("pose"), data("lights"))
    type_sentence(sentence)
    wait("window.__in.some(([t, m]) => m.type === 'transcript.final' && m.payload.speaker === 'assistant')", 8)
    still()
    sent = outgoing("session.input_text")[0]["t"]
    command = incoming("vehicle.command")[0]["t"]
    reply = outgoing("vehicle.result")[0]["t"]
    completed = incoming("tool.completed")[0]["t"]
    spoken_at = [e for e in incoming("transcript.final") if e["speaker"] == "assistant"][-1]["t"]
    moves = page.js("window.__watch.disconnect(), window.__moves")
    changed = [t for t, p, lamp in moves if (p, lamp) != before and t >= command]
    last = (moves[-1][1], moves[-1][2]) if moves else before
    settled = next((t for t, p, lamp in moves if (p, lamp) == last), None)
    rounds.setdefault("1 input to vehicle.command (provider + agent + socket)", []).append(command - sent)
    rounds.setdefault("2 command received to answer sent (controller accepts)", []).append(reply - command)
    rounds.setdefault("3 command to tool.completed (UI-runtime round trip)", []).append(completed - command)
    if changed:
        rounds.setdefault("4 command to first drawn change", []).append(changed[0] - command)
    if settled:
        rounds.setdefault("5 command to movement complete", []).append(settled - command)
    rounds.setdefault("6 input to scripted reply text", []).append(spoken_at - sent)


for label, pair in (("lamp", ("Farları yak.", "Farları söndür.")), ("door", ("Sürücü kapısını aç.", "Sürücü kapısını kapat."))):
    rounds: dict[str, list[float]] = {}
    for _ in range(10):
        for sentence in pair:
            measure(sentence, rounds)
    metrics[f"latency_ms {label} (20 runs, scripted provider, no speech)"] = {
        name: {"median": round(statistics.median(values), 1), "p95": round(sorted(values)[int(len(values) * 0.95) - 1], 1), "max": round(max(values), 1), "n": len(values)}
        for name, values in sorted(rounds.items())
    }

# ------------------------------------------------------------------ one session throughout; stopping it
stops = page.js("window.__in.filter(([t, m]) => m.type === 'session.state' && m.payload.state === 'stopped').length")
lag = [below for _, below in metrics["transcript_pixels_below_view"] if below is not None]
check("the transcript keeps showing the newest line", lag and max(lag) < 24, {"largest": max(lag, default=None), "entries": len(lag)})
check("the session stayed active through everything", has(button("Oturumu bitir")) and stops == 0)
click("Oturumu bitir")
wait(button("Oturumu başlat"))
check("the session stops normally afterwards", has(button("Oturumu başlat")))

# ------------------------------------------------------------------ no model on this computer
glb, json_file = MODEL_DIR / "vehicle.glb", MODEL_DIR / "vehicle.json"
backup = MODEL_DIR / "vehicle.json.keep"
shutil.move(json_file, backup)
try:
    page.call("Page.reload")
    check("without a model the garage says so", wait_phase("missing", "ready", "error") == "missing", phase())
    start_session()
    answer = say("Farları yak.")
    check("without a model the assistant says it cannot", answer["error"] == "VEHICLE_NOT_READY" and "yüklü değil" in answer["text"], answer)
    click("Oturumu bitir")
finally:
    shutil.move(backup, json_file)
page.call("Page.reload")
check("the model is back", wait_phase("ready", "error", "missing") == "ready", phase())

check("no CSP violation", page.js("window.__v") == [], page.js("window.__v"))
check("no paid provider was used", all(e.get("provider_id", "fake-scripted") == "fake-scripted" for e in outgoing("session.start")))

(OUT / "voice.json").write_text(json.dumps({"checks": results, "metrics": metrics}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"{len(results) - len(failures)}/{len(results)} checks passed")
for name in failures:
    print("FAIL", name, json.dumps(results[name]["detail"], ensure_ascii=False)[:400])
print(json.dumps({k: v for k, v in metrics.items() if k != "sentences"}, indent=1, ensure_ascii=False))
sys.exit(1 if failures else 0)
