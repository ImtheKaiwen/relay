"""Drive the packaged UI-lab build through WebView2's debug port and report CSP behaviour.

    VITE_UI_LAB=1 pnpm exec tauri build --no-bundle --features ui-lab \
        --config '{"identifier":"app.relay.csptest"}'
    # `ui-lab` removes the credential vault and the runtime; the build fails without it.
    # start the exe with WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9334, then:
    uv run --project services/relay-runtime python scripts/windows/csp_probe.py <report-dir>

Uses real mouse and keyboard input events. Includes a positive control: a ``<style>`` without a
nonce must be blocked, otherwise the run proves nothing about the policy.
"""

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from websockets.sync.client import connect

PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9334
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


class Page:
    def __init__(self) -> None:
        for _ in range(60):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                page = next(t for t in targets if t.get("type") == "page")
                break
            except (OSError, StopIteration):
                time.sleep(0.5)
        else:
            raise SystemExit("no debuggable page")
        self.ws = connect(page["webSocketDebuggerUrl"], max_size=2**26)
        self.seq = 0

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == self.seq:
                return message.get("result", {})

    def js(self, expression: str) -> Any:
        result = self.call(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True
        )
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"]["exception"]["description"])
        return result["result"].get("value")

    def click(self, selector: str) -> None:
        box = self.js(
            f"(() => {{ const r = {selector}.getBoundingClientRect();"
            " return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()"
        )
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, button="left", clickCount=1, **box)
        time.sleep(0.4)

    def key(self, key: str, code: int, text: str = "") -> None:
        extra = {"text": text} if text else {}
        self.call(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key=key,
            windowsVirtualKeyCode=code,
            **extra,
        )
        self.call("Input.dispatchKeyEvent", type="keyUp", key=key, windowsVirtualKeyCode=code)
        time.sleep(0.3)

    def shot(self, name: str) -> None:
        data = self.call("Page.captureScreenshot", format="png")["data"]
        (OUT / f"{name}.png").write_bytes(base64.b64decode(data))


BUTTON = "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === '{}')"
TRIGGER = "document.querySelector('[data-slot=select-trigger]')"
ACTIVE = "document.activeElement?.textContent?.trim().slice(0, 40) ?? ''"

LISTENER = (
    "window.__v = []; document.addEventListener('securitypolicyviolation',"
    " e => window.__v.push(e.effectiveDirective + ' ' + (e.blockedURI || ''))); 1"
)

page = Page()
# Listen from before the first script runs, so violations during load are counted too.
page.call("Page.enable")
page.call("Page.addScriptToEvaluateOnNewDocument", source=LISTENER)
page.call("Page.reload")
time.sleep(2.0)
for _ in range(40):
    if page.js("!!document.querySelector('[data-slot=showcase]')"):
        break
    time.sleep(0.25)
# Contrast and focus visibility, measured from computed styles. Colours are resolved through a
# canvas so oklab()/color-mix() values are read as sRGB, composited on the page background.
MEASURE = """
(() => {
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const rgb = (colour, under) => {
    ctx.clearRect(0, 0, 1, 1);
    for (const c of [under, colour]) { ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); }
    return [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const lum = (v) => v.map(x => x / 255).map(x => x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4)
    .reduce((a, x, i) => a + x * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [h, l] = [lum(a), lum(b)].sort((x, y) => y - x); return +((h + 0.05) / (l + 0.05)).toFixed(2); };
  const body = getComputedStyle(document.body).backgroundColor;
  const card = getComputedStyle(document.querySelector('[data-slot=card]')).backgroundColor;
  const out = {};
  for (const b of document.querySelectorAll('button[data-slot=button], button[data-slot=select-trigger]')) {
    const s = getComputedStyle(b);
    const bg = rgb(s.backgroundColor, card);
    out[b.textContent.trim()] = {text: ratio(rgb(s.color, `rgb(${bg})`), bg)};
  }
  const trigger = getComputedStyle(document.querySelector('[data-slot=select-trigger]'));
  out.control_border_on_card = ratio(rgb(trigger.borderTopColor, card), rgb(card, body));
  return out;
})()
"""
FOCUS = (
    "(() => { const e = document.activeElement, s = getComputedStyle(e);"
    " return {name: e.textContent.trim().slice(0, 20), visible: e.matches(':focus-visible'),"
    " outline: s.outlineStyle + ' ' + s.outlineWidth, ring: s.boxShadow !== 'none'}; })()"
)

report: dict[str, Any] = {}
report["url"] = page.js("location.href")
# Credential isolation, read-only: the lab host must report no key and no runtime. (Save and
# delete are never invoked here, so a broken build could not damage a real stored key.)
report["lab_credential_status"] = page.js(
    "window.__TAURI_INTERNALS__.invoke('credential_status')"
)
report["lab_runtime_status"] = page.js("window.__TAURI_INTERNALS__.invoke('runtime_status')")
report["lab_runtime_connection"] = page.js(
    "window.__TAURI_INTERNALS__.invoke('runtime_connection')"
)
report["nonce_present"] = page.js(
    "!!document.querySelector('style[data-csp-nonce]')?.nonce"
)
report["styles_at_start"] = page.js(
    "[...document.querySelectorAll('style')].map(s => ({nonce: !!s.nonce, len: s.textContent.length}))"
)
report["primary_button_colors"] = page.js(
    "(() => { const s = getComputedStyle(" + BUTTON.format("Diyaloğu aç") + ");"
    " return {text: s.color, background: s.backgroundColor}; })()"
)
report["stylesheet_applied"] = page.js(
    "getComputedStyle(document.querySelector('[data-slot=button]')).borderRadius"
)
page.shot("01-start")

report["contrast_light"] = page.js(MEASURE)
focus = []
for _ in range(4):
    page.key("Tab", 9)
    focus.append(page.js(FOCUS))
report["keyboard_focus"] = focus
page.js("document.activeElement.blur(); 1")

# Dialog: focus trap, scroll lock, Escape.
page.click(BUTTON.format("Diyaloğu aç"))
report["dialog_open"] = page.js("!!document.querySelector('[role=dialog]')")
report["dialog_focus_inside"] = page.js(
    "document.querySelector('[role=dialog]').contains(document.activeElement)"
)
report["dialog_scroll_locked"] = page.js("getComputedStyle(document.body).overflow")
report["dialog_body_pointer_events"] = page.js("getComputedStyle(document.body).pointerEvents")
report["dialog_style_tags"] = page.js(
    "[...document.querySelectorAll('style')].map(s => ({nonce: !!s.nonce, applied: !!s.sheet,"
    " len: s.textContent.length}))"
)
seen = []
for _ in range(5):
    page.key("Tab", 9)
    seen.append(page.js("document.querySelector('[role=dialog]').contains(document.activeElement)"))
report["dialog_tab_stays_inside"] = all(seen)
page.shot("02-dialog")
page.key("Escape", 27)
report["dialog_closed_by_escape"] = page.js("!document.querySelector('[role=dialog]')")
report["dialog_focus_returned"] = page.js(ACTIVE)
report["scroll_unlocked"] = page.js("getComputedStyle(document.body).overflow")

# Popover.
page.click(BUTTON.format("Açılır bilgi"))
report["popover_rect"] = page.js(
    "(() => { const p = document.querySelector('[data-slot=popover-content]');"
    " if (!p) return null; const r = p.getBoundingClientRect();"
    " const t = [...document.querySelectorAll('button')].find(b => b.textContent === 'Açılır bilgi')"
    ".getBoundingClientRect();"
    " return {below_trigger: r.top >= t.bottom - 1, width: Math.round(r.width),"
    " in_body: p.closest('[data-slot=showcase]') === null}; })()"
)
page.shot("03-popover")
page.key("Escape", 27)

# Select: keyboard open, position, choose dark.
page.js(f"{TRIGGER}.focus(); 1")
page.key("Enter", 13, "\r")
report["select_open"] = page.js("!!document.querySelector('[data-slot=select-content]')")
report["select_position"] = page.js(
    "(() => { const c = document.querySelector('[data-slot=select-content]').getBoundingClientRect();"
    f" const t = {TRIGGER}.getBoundingClientRect();"
    " return {below: c.top >= t.bottom - 1, aligned: Math.abs(c.left - t.left) < 8}; })()"
)
page.shot("04-select")
page.key("ArrowDown", 40)
page.key("ArrowDown", 40)
page.key("Enter", 13, "\r")
report["theme_after_select"] = page.js("document.documentElement.dataset.theme")
time.sleep(0.3)
report["contrast_dark"] = page.js(MEASURE)
report["dark_background"] = page.js("getComputedStyle(document.body).backgroundColor")

# Scroll area.
report["scroll_area"] = page.js(
    "(() => { const v = document.querySelector('[data-slot=scroll-area-viewport]');"
    " v.scrollTop = 120; return {scrollable: v.scrollHeight > v.clientHeight, moved: v.scrollTop,"
    " scrollbarHidden: getComputedStyle(v).scrollbarWidth}; })()"
)

# Toast.
page.click(BUTTON.format("Bildirim göster"))
time.sleep(0.8)
report["toast"] = page.js(
    "(() => { const t = document.querySelector('[data-sonner-toast], [data-slot=toast]');"
    " if (!t) return null; const s = getComputedStyle(t), r = t.getBoundingClientRect();"
    " return {position: s.position, background: s.backgroundColor, bottom: Math.round(r.bottom),"
    " viewport: innerHeight}; })()"
)
page.shot("05-dark-toast")
page.click(BUTTON.format("Diyaloğu aç"))
page.shot("06-dark-dialog")
page.key("Escape", 27)

# Same checks in the light theme.
page.js(f"{TRIGGER}.focus(); 1")
page.key("Enter", 13, "\r")
page.key("ArrowUp", 38)
page.key("Enter", 13, "\r")
report["theme_back_to_light"] = page.js("document.documentElement.dataset.theme")
report["light_background"] = page.js("getComputedStyle(document.body).backgroundColor")
page.click(BUTTON.format("Bildirim göster"))
page.shot("07-light-toast")
page.click(BUTTON.format("Diyaloğu aç"))
page.shot("08-light-dialog")
page.key("Escape", 27)

report["violations_before_control"] = page.js("window.__v.slice()")

# Positive control: the policy must block a style element without a nonce.
report["control_unnonced_style_blocked"] = page.js(
    "new Promise(done => { const before = window.__v.length; const s = document.createElement('style');"
    " s.textContent = 'body{outline:1px solid red}'; document.head.append(s);"
    " setTimeout(() => { const blocked = window.__v.length > before; s.remove(); done(blocked); }, 300); })"
)

(OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(report, indent=2, ensure_ascii=False))
