"""Emotion in the packaged app: asked once, model loads by itself, real analysis, retry state.

Audio is a local speech RECORDING fed in place of the microphone (not a device test), the
provider is the free scripted one (it takes no style notes), and the model is the real one
beside the executable. TEST identifier and debug port as for ui_walk.py.
    uv run --project services/relay-runtime python scripts/windows/ui_emotion.py <out-dir> <wav>
    uv run ... python scripts/windows/ui_emotion.py <out-dir> --no-model
Keep <out-dir> and the WAV outside the repository.
"""

from __future__ import annotations

import base64
import json
import sys
import time
import wave
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
OUT, SOURCE = Path(sys.argv[1]), sys.argv[2]
_walk = (HERE / "ui_walk.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "walk_lib", "__file__": str(HERE / "ui_walk.py")}
sys.argv = ["ui_emotion", str(OUT)]
exec(compile(_walk[: _walk.index('page.call("Page.enable")\npage.call(')], "ui_walk.py", "exec"), _ns)  # noqa: S102
page, viewport, click, wait, button = (_ns[k] for k in ("page", "viewport", "click", "wait", "button"))

LINE = "(document.querySelector('.emotion-line')?.textContent ?? '')"
DIALOG = "!!document.querySelector('[role=dialog] input[role=switch]')"
SWITCHES = "[...document.querySelectorAll('[role=dialog] input[role=switch]')]"
PREFS = "JSON.parse(localStorage.getItem('relay.preferences.v1'))"
no_model = SOURCE == "--no-model"

inject = "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective));"
if not no_model:
    with wave.open(SOURCE, "rb") as handle:
        assert (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) == (16000, 1, 2)
        pcm = base64.b64encode(handle.readframes(handle.getnframes())).decode()
    inject += (
        "navigator.mediaDevices.getUserMedia = async () => {"
        f" const raw = atob('{pcm}'); const n = raw.length / 2;"
        " const context = new AudioContext(); const clip = context.createBuffer(1, n, 16000); const data = clip.getChannelData(0);"
        " for (let i = 0; i < n; i++) { let v = raw.charCodeAt(2*i) | (raw.charCodeAt(2*i+1) << 8); data[i] = (v > 32767 ? v - 65536 : v) / 32768; }"
        " const source = context.createBufferSource(); source.buffer = clip; source.loop = true;"
        " const out = context.createMediaStreamDestination(); source.connect(out); source.start(); await context.resume();"
        " window.__synthetic = true; return out.stream; };"
    )


def start(prefs: str) -> None:
    page.js(f"localStorage.clear(); localStorage.setItem('relay.preferences.v1', JSON.stringify({prefs})); 1")
    page.call("Page.reload")
    wait(button("Oturumu başlat"), 40)


page.call("Page.enable")
page.call("Page.addScriptToEvaluateOnNewDocument", source=inject)
viewport(1280, 800)
BASE = "{theme: 'dark', onboardingCompleted: true, model: {providerId: 'fake-scripted', modelId: 'fake-scripted-v1'}}"
checks: dict[str, bool] = {}
seen: list[str] = []

start(BASE)
wait(DIALOG, 30)
checks["asked, with both permissions off"] = page.js(SWITCHES + ".map(s => s.checked)") == [False, False]
checks["sharing cannot be granted without analysis"] = page.js(SWITCHES + "[1].disabled")
page.js(SWITCHES + "[0].click(); 1")
time.sleep(0.2)
page.js(SWITCHES + "[1].click(); 1")
time.sleep(0.2)
click("Kaydet")
began = time.monotonic()
if no_model:
    wait(LINE + ".includes('kullanılamıyor')", 30)
    seen.append(page.js(LINE))
    checks["a missing model is said plainly"] = True
    checks["with a retry button"] = page.js(button("Yeniden dene") + " !== undefined && !!" + button("Yeniden dene"))
else:
    wait(LINE + ".includes('Hazır')", 60)
    load_seconds = time.monotonic() - began
    checks["the model loaded by itself"] = True
checks["the answer is remembered"] = page.js(PREFS + ".emotionAsked") is True and page.js(PREFS + ".emotionMode") == "adaptive"

wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
click("Oturumu başlat")
wait(button("Oturumu bitir"))
checks["voice works either way"] = True
if not no_model:
    click("Mikrofonu aç")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        text = page.js(LINE)
        if text and text not in seen:
            seen.append(text)
        time.sleep(0.5)
    checks["the recording was used, not a microphone"] = page.js("window.__synthetic === true")
    checks["real estimates were shown"] = any("Tahmini ses tonu:" in t for t in seen)
    checks["no percentage is shown"] = not any("%" in t for t in seen)
click("Oturumu bitir")
time.sleep(1.5)
if not no_model:
    checks["nothing stays on screen after the session"] = "Hazır" in page.js(LINE)

page.js("location.reload(); 1")
time.sleep(1)
wait(button("Oturumu başlat"), 40)
time.sleep(3)
checks["not asked a second time"] = page.js(DIALOG) is False
checks["no CSP violation"] = page.js("window.__v") == []
print(json.dumps({"checks": checks, "states_seen": seen, "load_seconds": None if no_model else round(load_seconds, 1)}, indent=1, ensure_ascii=False))
sys.exit(0 if all(checks.values()) else 1)
