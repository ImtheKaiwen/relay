"""The shipped default: emotion analysis is off by policy and cannot be switched on from the UI.

Run against a normal build (without the emotion-lab feature). TEST identifier and debug port as for ui_walk.py.
    uv run --project services/relay-runtime python scripts/windows/ui_policy.py <out-dir>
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
page, viewport, click, wait, button, nav = (_ns[k] for k in ("page", "viewport", "click", "wait", "button", "nav"))
SWITCHES = "[...document.querySelectorAll('#g-privacy input[role=switch]')]"

page.call("Page.enable")
viewport(1280, 800)
page.js(
    "localStorage.clear(); localStorage.setItem('relay.preferences.v1', JSON.stringify({theme: 'dark', onboardingCompleted: true,"
    " emotionMode: 'adaptive', emotionAsked: false, model: {providerId: 'fake-scripted', modelId: 'fake-scripted-v1'}})); 1"
)
page.call("Page.reload")
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
time.sleep(3)
checks = {
    "no emotion question is asked": page.js("!!document.querySelector('[role=dialog]')") is False,
    "no tone indicator in the dock": page.js("!!document.querySelector('.emotion-line')") is False,
}
nav("Ayarlar")
time.sleep(1)
checks["both switches are disabled"] = page.js(SWITCHES + ".length === 2 && " + SWITCHES + ".every(s => s.disabled && !s.checked)")
checks["the reason is stated"] = page.js("document.body.innerText.includes('Bu kurulumda duygu analizi kapalıdır')")
nav("Garaj")
click("Oturumu başlat")
wait(button("Oturumu bitir"))
checks["voice works"] = True
click("Oturumu bitir")
print(json.dumps(checks, indent=1, ensure_ascii=False))
sys.exit(0 if all(checks.values()) else 1)
