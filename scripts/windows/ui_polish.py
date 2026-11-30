"""Screenshots and layout checks of the packaged app's main views (visual polish passes).

TEST identifier and debug port as for ui_walk.py; the free scripted provider only; the
microphone is replaced by a quiet synthetic tone, so no device is opened. With a vehicle model
in the test profile the pictures show it: those must stay out of git.
    uv run --project services/relay-runtime python scripts/windows/ui_polish.py <out-dir>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
_walk = (HERE / "ui_walk.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "walk_lib", "__file__": str(HERE / "ui_walk.py")}
exec(compile(_walk[: _walk.index('page.call("Page.enable")\npage.call(')], "ui_walk.py", "exec"), _ns)  # noqa: S102
page, viewport, click, wait, has, button, theme, shot, nav, report = (
    _ns[k] for k in ("page", "viewport", "click", "wait", "has", "button", "theme", "shot", "nav", "report")
)

TONE = (
    "navigator.mediaDevices.getUserMedia = async () => {"
    " const context = new AudioContext(); const osc = context.createOscillator(); const gain = context.createGain();"
    " osc.frequency.value = 220; gain.gain.value = 0.05; const out = context.createMediaStreamDestination();"
    " osc.connect(gain); gain.connect(out); osc.start(); await context.resume(); return out.stream; };"
    "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective));"
)
PREFS = (
    "{theme: 'dark', onboardingCompleted: true, emotionMode: 'off', emotionAsked: false,"
    " model: {providerId: 'fake-scripted', modelId: 'fake-scripted-v1'}}"
)
SEND = "[data-slot=transcript-panel] form.composer input"


def pictures(name: str) -> None:
    for value in ("dark", "light"):
        theme(value)
        shot(f"{name}-{value}")
    theme("dark")


def say(sentence: str, pause: float = 2.2) -> None:
    wait(f"document.querySelector('{SEND}') && !document.querySelector('{SEND}').disabled", 15)
    page.js(f"document.querySelector('{SEND}').focus(); 1")
    page.call("Input.insertText", text=sentence)
    page.key("Enter", 13, "\r")
    time.sleep(pause)


def panel(open_: bool) -> None:
    shown = page.js("document.querySelector('[aria-label=\"Transkript paneli\"]')?.getAttribute('aria-pressed') === 'true'")
    if shown != open_:
        page.js("document.querySelector('[aria-label=\"Transkript paneli\"]').click(); 1")
        time.sleep(0.6)


page.call("Page.enable")
page.call("Page.addScriptToEvaluateOnNewDocument", source=TONE)
viewport(1440, 900)
page.js("localStorage.clear(); 1")
page.js(f"localStorage.setItem('relay.preferences.v1', JSON.stringify({PREFS})); 1")
page.call("Page.reload")
wait("document.querySelector('.splash')")
time.sleep(0.5)
shot("00-splash")

wait("document.querySelector('[role=dialog] input[role=switch], [role=dialog] [role=switch]')", 40)
time.sleep(0.5)
pictures("01-emotion-question")
click("Kaydet")
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
time.sleep(3)
panel(False)
pictures("02-garage-idle")

click("Oturumu başlat")
wait(button("Oturumu bitir"))
click("Mikrofonu aç")
time.sleep(1)
panel(True)
for sentence in ("Merhaba, beni duyuyor musun?", "Sürücü kapısını aç.", "Farları yak.", "Aracın kapıları şu anda açık mı?"):
    say(sentence)
pictures("03-session-transcript")

say("görev ekle: Lastik basıncını kontrol et", 0.5)
wait("document.querySelector('[role=alertdialog]')")
time.sleep(0.6)
pictures("04-approval")
click("İzin ver")
time.sleep(2.5)
say("Bagajı aç ve camları indir, sonra aracı sol taraftan göster.")
pictures("05-long-transcript")
panel(False)
pictures("06-session-panel-closed")

if has(button("Kontroller")):
    click("Kontroller")
    time.sleep(0.6)
    pictures("07-vehicle-controls")
    click("Kontroller")

page.js("document.querySelector('[data-slot=sidebar-trigger]').click(); 1")
time.sleep(0.6)
pictures("08-sidebar-collapsed")
page.js("document.querySelector('[data-slot=sidebar-trigger]').click(); 1")
time.sleep(0.4)

nav("Görevler")
pictures("09-tasks")
nav("Ayarlar")
time.sleep(0.8)
pictures("10-settings-top")
for index, group in enumerate(("g-model", "g-audio", "g-privacy", "g-diagnostics")):
    page.js(f"document.getElementById('{group}').scrollIntoView({{block: 'start'}}); 1")
    time.sleep(0.5)
    pictures(f"11-settings-{index}-{group[2:]}")

# Emotion: turn local analysis on and catch the states the dock shows.
page.js("document.getElementById('g-privacy').scrollIntoView({block: 'start'}); 1")
time.sleep(0.4)
page.js("document.querySelector('#g-privacy input[role=switch], #g-privacy [role=switch]').click(); 1")
time.sleep(0.12)
nav("Garaj")
shot("12-emotion-loading-dark")
time.sleep(4)
pictures("13-emotion-ready-or-estimate")

for width, height in ((1100, 700), (960, 640), (700, 600)):
    viewport(width, height)
    time.sleep(0.8)
    panel(False)
    shot(f"14-narrow-{width}-garage-dark")
    panel(True)
    shot(f"15-narrow-{width}-transcript-dark")
    if width < 960 or has("document.querySelector('[data-slot=sheet-content]')"):
        page.key("Escape", 27)
        time.sleep(0.6)
    else:
        panel(False)
    if width >= 768:
        nav("Ayarlar")
        page.js("document.getElementById('g-appearance').scrollIntoView({block: 'start'}); 1")
        time.sleep(0.5)
        shot(f"16-narrow-{width}-settings-dark")
        nav("Garaj")

viewport(1440, 900)
click("Oturumu bitir")
time.sleep(1)

shots = report["shots"]
summary = {
    "shots": len(shots),
    "page_scrolls_sideways": [n for n, s in shots.items() if s["layout"]["pageScrollX"]],
    "outside_window": {n: s["layout"]["outside"] for n, s in shots.items() if s["layout"]["outside"]},
    "saturated_colours": {n: s["audit"]["offenders"][:3] for n, s in shots.items() if s["audit"]["offenders"]},
    "dock_problems": {
        n: s["dock"] for n, s in shots.items()
        if s["dock"] and (s["dock"]["overlap"] or s["dock"]["clipped"] or s["dock"]["cut"] or not s["dock"]["controlReachable"])
    },
    "low_contrast": {n: s["contrast"] for n, s in shots.items() if s["contrast"] and s["contrast"] != [] and s["contrast"] != {}},
    "approval": {n: s["approval"] for n, s in shots.items() if s["approval"]},
    "csp_violations": page.js("window.__v"),
}
(Path(sys.argv[1]) / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False)[:3500])
