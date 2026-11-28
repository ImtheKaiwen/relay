"""The packaged app's microphone path, with a SYNTHETIC tone instead of a microphone.

    "Mikrofonu aç" -> getUserMedia (replaced in this test page) -> AudioWorklet (16 kHz PCM16)
    -> loopback WebSocket -> runtime

No microphone is opened and no permission prompt is answered: this is NOT a real device test.
It proves that frames leave the packaged UI and arrive at the packaged runtime, counted by the
runtime's own session summary. TEST identifier, debug port and the fake provider only.
    uv run --project services/relay-runtime python scripts/windows/ui_audio.py <data-dir>
<data-dir> is that test profile's data folder (for diagnostics.log).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
DATA = Path(sys.argv[1])
_walk = (HERE / "ui_walk.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "walk_lib", "__file__": str(HERE / "ui_walk.py")}
sys.argv = ["ui_audio", str(HERE.parent.parent / ".local" / "wp05d4" / "audio")]
exec(compile(_walk[: _walk.index('page.call("Page.enable")\npage.call(')], "ui_walk.py", "exec"), _ns)  # noqa: S102
page, viewport, click, wait, button = (_ns[k] for k in ("page", "viewport", "click", "wait", "button"))

TONE = (
    "navigator.mediaDevices.getUserMedia = async () => {"
    " const context = new AudioContext(); const osc = context.createOscillator(); const gain = context.createGain();"
    " osc.frequency.value = 220; gain.gain.value = 0.3; const out = context.createMediaStreamDestination();"
    " osc.connect(gain); gain.connect(out); osc.start(); await context.resume(); window.__synthetic = true; return out.stream; };"
    "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective));"
)

page.call("Page.enable")
page.call("Page.addScriptToEvaluateOnNewDocument", source=TONE)
viewport(1280, 800)
page.js(
    "localStorage.clear(); localStorage.setItem('relay.preferences.v1', JSON.stringify({theme: 'dark', onboardingCompleted: true,"
    " emotionMode: 'off', emotionAsked: true, model: {providerId: 'fake-scripted', modelId: 'fake-scripted-v1'}})); 1"
)
page.call("Page.reload")
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
click("Oturumu başlat")
wait(button("Oturumu bitir"))
click("Mikrofonu aç")
wait(button("Mikrofonu kapat"), 15)
time.sleep(6)
status = page.js("document.querySelector('[data-testid=mic-status]')?.textContent ?? ''")
synthetic = page.js("window.__synthetic === true")
click("Oturumu bitir")
time.sleep(1.5)

entries = [json.loads(line) for line in (DATA / "diagnostics.log").read_text(encoding="utf-8").splitlines()]
summary = [e for e in entries if e["event"] == "session.summary"][-1]
checks = {
    "the synthetic source was used, not a microphone": synthetic,
    "about 50 frames a second reached the runtime": summary.get("mic_frames", 0) >= 250,
    "they carried signal": summary.get("mic_signal_frames", 0) >= 0.9 * summary.get("mic_frames", 1),
    "and were taken by the Gateway bridge": summary.get("mic_forwarded", 0) >= 0.95 * summary.get("mic_frames", 1),
    "nothing was dropped": summary.get("mic_dropped", 0) <= 5,
    "no CSP violation": page.js("window.__v") == [],
}
print(json.dumps({"ui_status": status, "runtime_summary": summary, "checks": checks}, indent=1, ensure_ascii=False))
sys.exit(0 if all(checks.values()) else 1)
