"""The paid-session consent card in the packaged app: where it is and whether it fits.

TEST identifier and debug port as for ui_walk.py. A paid model is selected so the card shows;
in a test build paid providers are disabled, so nothing can be started and nothing is billed.
    uv run --project services/relay-runtime python scripts/windows/ui_consent.py <out-dir>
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
page, viewport, click, wait, has, button, theme = (_ns[k] for k in ("page", "viewport", "click", "wait", "has", "button", "theme"))
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# Where the card sits relative to the car's stage, and whether any of it is cut off.
MEASURE = r"""
(() => {
  const card = document.querySelector('[data-testid=live-test-consent]');
  if (!card) return null;
  const box = (e) => { if (!e) return null; const r = e.getBoundingClientRect(); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; };
  const stage = document.querySelector('[data-slot=vehicle-stage]');
  const canvas = document.querySelector('[data-slot=vehicle-canvas], [data-slot=stage-placeholder]');
  const dock = document.querySelector('[data-slot=voice-dock]');
  const cross = (a, b) => !!a && !!b && a.x < b.x + b.w - 1 && b.x < a.x + a.w - 1 && a.y < b.y + b.h - 1 && b.y < a.y + a.h - 1;
  const scroller = (() => { for (let e = card; e; e = e.parentElement) { const o = getComputedStyle(e).overflowY; if ((o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight + 1) return {client: e.clientHeight, content: e.scrollHeight}; } return null; })();
  const start = [...card.querySelectorAll('button')].pop();
  start.scrollIntoView({block: 'nearest'});
  const s = start.getBoundingClientRect();
  const hit = document.elementFromPoint(s.x + s.width / 2, s.y + s.height / 2);
  const result = {card: box(card), stage: box(stage), car: box(canvas), dock: box(dock), insideStage: !!stage && stage.contains(card),
    coversCar: cross(box(card), box(canvas)), coversDock: cross(box(card), box(dock)), cardScrolls: scroller,
    startReachable: start === hit || start.contains(hit), sideways: document.documentElement.scrollWidth > innerWidth, viewport: [innerWidth, innerHeight]};
  card.scrollIntoView({block: 'start'});
  return result;
})()
"""

page.call("Page.enable")
viewport(1280, 800)
# Store the choice of a paid model as the app would; in a test build it cannot be started.
page.js(
    "localStorage.clear(); localStorage.setItem('relay.preferences.v1', JSON.stringify({theme: 'dark', onboardingCompleted: true,"
    " emotionMode: 'off', emotionAsked: true, model: {providerId: 'openai-realtime-gateway', modelId: 'gpt-realtime'}})); 1"
)
page.call("Page.reload")
# Older builds show the card in the stage at once; newer ones open it from the dock.
wait("document.querySelector('[data-testid=live-test-consent]') || [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Canlı testi hazırla')", 40)
time.sleep(1.5)
OPEN = "document.querySelector('[data-testid=live-test-consent]') || [...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Canlı testi hazırla')?.click(); 1"
CLOSE = "document.querySelector('[data-slot=dialog-close]')?.click(); 1"
car_when_closed = page.js("(() => { const c = document.querySelector('[data-slot=vehicle-canvas], [data-slot=stage-placeholder]').getBoundingClientRect(); const hit = document.elementFromPoint(c.x + c.width / 2, c.y + c.height / 2); return !!hit?.closest('[data-slot=vehicle-stage]') && !document.querySelector('[data-testid=live-test-consent]'); })()")
time.sleep(2.5)
report: dict[str, Any] = {"car_unobstructed_before_opening": car_when_closed, "sizes": {}}
for width, height in ((960, 540), (960, 640), (1280, 800), (1920, 1040)):
    viewport(width, height)
    time.sleep(0.9)
    for name, extra in (("", False), ("-transcript", True)):
        if extra:
            if not has(button("Transkript")) and not has("[...document.querySelectorAll('button')].some(b => b.textContent.includes('Transkript'))"):
                continue
            page.js("[...document.querySelectorAll('button')].find(b => b.textContent.includes('Transkript') || b.getAttribute('aria-label') === 'Transkript paneli')?.click(); 1")
            time.sleep(1.0)
            if has("document.querySelector('[data-slot=sheet-content]')"):
                page.js(button("Transkript panelini kapat") + "?.click(); 1")
                time.sleep(0.6)
                continue
        key = f"{width}x{height}{name}"
        page.js(OPEN)
        time.sleep(0.8)
        report["sizes"][key] = page.js(MEASURE)
        for appearance in ("dark", "light") if (width, height) == (1280, 800) else ("dark",):
            theme(appearance)
            time.sleep(0.4)
            page.shot(f"consent-{key}-{appearance}")
            (Path(_ns["OUT"]) / f"consent-{key}-{appearance}.png").replace(OUT / f"consent-{key}-{appearance}.png")
        page.js(CLOSE)
        time.sleep(0.5)
        if extra:
            page.js("[...document.querySelectorAll('button')].find(b => b.textContent.includes('Transkript') || b.getAttribute('aria-label') === 'Transkript paneli')?.click(); 1")
            time.sleep(0.6)
(OUT / "consent.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(report, indent=1, ensure_ascii=False))
