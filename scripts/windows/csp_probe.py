"""Drive the packaged UI-lab build through WebView2's debug port and report CSP behaviour.

    VITE_UI_LAB=1 pnpm exec tauri build --no-bundle --config '{"identifier":"app.relay.csptest"}'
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
report: dict[str, Any] = {}
report["url"] = page.js("location.href")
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
