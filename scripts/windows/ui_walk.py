"""Walk the packaged Relay UI through its main states, take screenshots and audit colours.

Run against a TEST-identifier build only (no credential vault, no paid provider):
    pnpm exec tauri build --no-bundle --config '{"identifier":"app.relay.csptest"}'
    # start target/release/relay-desktop.exe with
    #   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9334
    uv run --project services/relay-runtime python scripts/windows/ui_walk.py <out-dir>

Uses the fake scripted provider: approval, SQLite task and reply audio are real app behaviour,
not mock-ups. The microphone is never opened and no permission is answered. The colour audit
reads every element's computed colours; anything saturated must be a known semantic colour.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
_probe = (HERE / "csp_probe.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "probe_lib"}
sys.argv = ["ui_walk", *sys.argv[1:]]
exec(compile(_probe[: _probe.index("BUTTON = ")], "csp_probe.py", "exec"), _ns)  # noqa: S102
Page = _ns["Page"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

page = Page()


def _ctrl_b() -> None:
    for kind in ("keyDown", "keyUp"):
        page.call("Input.dispatchKeyEvent", type=kind, key="b", code="KeyB", windowsVirtualKeyCode=66, modifiers=2)


page.key_ctrl_b = _ctrl_b

# Computed colours of every element; returns the saturated ones that are not semantic.
AUDIT = r"""
(() => {
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const rgba = (c) => { ctx.clearRect(0,0,1,1); ctx.fillStyle = '#000'; ctx.fillStyle = c; ctx.fillRect(0,0,1,1); return [...ctx.getImageData(0,0,1,1).data]; };
  const root = getComputedStyle(document.documentElement);
  const semantic = ['--destructive', '--warning', '--destructive-foreground'].map(n => rgba(root.getPropertyValue(n).trim()));
  const isSemantic = (v) => semantic.some(s => [0,1,2].every(i => Math.abs(s[i]-v[i]) <= 12));
  const found = [];
  let checked = 0;
  const props = ['color','background-color','border-top-color','border-left-color','outline-color','fill','stroke','accent-color','caret-color','text-decoration-color'];
  for (const el of document.querySelectorAll('body, body *')) {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    checked += 1;
    const values = props.map(p => [p, s.getPropertyValue(p)]);
    for (const [p, text] of values) {
      if (!text || text === 'none' || text === 'auto' || text.startsWith('url')) continue;
      const v = rgba(text);
      if (v[3] < 16) continue;
      if (Math.max(...v.slice(0,3)) - Math.min(...v.slice(0,3)) > 14 && !isSemantic(v))
        found.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0,40)} ${p}=${text}`);
    }
    for (const p of ['background-image','box-shadow']) {
      for (const m of (s.getPropertyValue(p).match(/(rgba?|oklab|oklch|color)\([^)]*\)|#[0-9a-f]{3,8}/gi) || [])) {
        const v = rgba(m);
        if (v[3] >= 16 && Math.max(...v.slice(0,3)) - Math.min(...v.slice(0,3)) > 14 && !isSemantic(v))
          found.push(`${el.tagName.toLowerCase()} ${p}=${m}`);
      }
    }
  }
  return {checked, offenders: [...new Set(found)].slice(0, 20)};
})()
"""
# Text contrast of every enabled element that owns visible text (disabled controls are exempt
# under WCAG and skipped). Background = nearest ancestors' colours composited.
CONTRAST = r"""
(() => {
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const paint = (layers) => { ctx.clearRect(0,0,1,1); for (const c of layers) { ctx.fillStyle = c; ctx.fillRect(0,0,1,1); } return [...ctx.getImageData(0,0,1,1).data].slice(0,3); };
  const lum = (v) => v.map(x => x/255).map(x => x <= 0.04045 ? x/12.92 : ((x+0.055)/1.055) ** 2.4).reduce((a,x,i) => a + x * [0.2126,0.7152,0.0722][i], 0);
  const low = [];
  let min = 99, checked = 0;
  for (const el of document.querySelectorAll('body *')) {
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own || el.closest('[disabled], [aria-disabled=true], .sr-only, svg, canvas')) continue;
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (!r.width || !r.height || s.visibility === 'hidden') continue;
    const chain = [];
    for (let e = el; e; e = e.parentElement) chain.unshift(getComputedStyle(e).backgroundColor);
    const bg = paint(['#fff', getComputedStyle(document.body).backgroundColor, ...chain]);
    const fg = paint([`rgb(${bg})`, s.color]);
    const [h, l] = [lum(fg), lum(bg)].sort((a,b) => b-a);
    const ratio = +((h+0.05)/(l+0.05)).toFixed(2);
    checked += 1; min = Math.min(min, ratio);
    const large = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.66 && +s.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) low.push(`${ratio} ${el.tagName.toLowerCase()} "${el.textContent.trim().slice(0,40)}"`);
  }
  return {checked, min, low: [...new Set(low)].slice(0, 15)};
})()
"""
OVERFLOW = (
    "(() => { const w = innerWidth;"
    " const wide = [...document.querySelectorAll('button, h1, h2, input, .card, [data-slot]')]"
    ".filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.right > w + 1 || r.left < -1); })"
    ".map(e => e.tagName + ' ' + (e.textContent || '').trim().slice(0, 30));"
    " return {viewport: [w, innerHeight], pageScrollX: document.documentElement.scrollWidth > w, outside: wide.slice(0, 8)}; })()"
)

report: dict[str, Any] = {"shots": {}, "violations": None}


def viewport(width: int, height: int, scale: float = 1.0) -> None:
    page.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=False)
    time.sleep(0.4)


def theme(value: str) -> None:
    page.js(f"document.documentElement.dataset.theme = '{value}'; 1")
    time.sleep(0.25)


# The voice dock must never be covered, cut off or unreachable, on any page.
OVERLAP = (
    "(() => { const d = document.querySelector('[data-slot=voice-dock]'); if (!d) return null;"
    " const a = d.getBoundingClientRect();"
    " const overlap = [...document.querySelectorAll('[data-slot=approval], [data-slot=transcript-panel], [data-slot=sidebar]')]"
    ".some(e => { const b = e.getBoundingClientRect(); return b.width && !e.closest('[data-slot=sheet-content]') &&"
    " a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1; });"
    " const clipped = d.scrollHeight > d.clientHeight + 1;"
    " const buttons = [...d.querySelectorAll('button')];"
    " const cut = buttons.some(e => { const r = e.getBoundingClientRect(); return r.bottom > innerHeight + 1 || r.right > innerWidth + 1; });"
    " const sheet = !!document.querySelector('[data-slot=sheet-content]');"
    " const first = buttons.find(e => !e.disabled);"
    " if (!first) return {overlap, clipped, cut, controlReachable: true};"
    " const r = first.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);"
    " return {overlap, clipped, cut, controlReachable: sheet || first.contains(hit)}; })()"
)
# A pending approval: both answers fully on screen and clickable.
APPROVAL = (
    "(() => { const c = document.querySelector('[data-slot=approval]'); if (!c) return null;"
    " const buttons = [...c.querySelectorAll('[data-slot=approval-actions] button')];"
    " return {buttons: buttons.length, reachable: buttons.every(b => { const r = b.getBoundingClientRect();"
    " return r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth &&"
    " b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }),"
    # What is being approved must be readable without scrolling.
    " summary: (() => { const s = c.querySelector('[data-slot=approval-summary]'), r = s.getBoundingClientRect(),"
    " box = c.querySelector('[data-slot=approval-body]').getBoundingClientRect();"
    " return r.top >= box.top - 1 && r.bottom <= box.bottom + 1 && s.contains(document.elementFromPoint(r.x + 8, r.y + r.height / 2)); })()}; })()"
)


# Canvas pixels are invisible to computed styles: read them. Any saturated painted pixel counts,
# except in the red error orb.
PIXELS = (
    "(() => { const out = {}; for (const c of document.querySelectorAll('canvas[data-slot=orb], canvas[data-slot=waveform]')) {"
    " if (c.dataset.state === 'error' || !c.width || !c.height) continue;"
    " const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let painted = 0, coloured = 0;"
    " for (let i = 0; i < d.length; i += 4) { if (d[i + 3] < 24) continue; painted++;"
    " if (Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]) > 14) coloured++; }"
    " out[c.dataset.slot] = {painted, coloured}; } return out; })()"
)

# A notification must cover nothing: no page content, control, approval or dock. Its own parts must
# fit inside it and its action must be clickable.
TOAST = (
    "(() => { const t = document.querySelector('[data-slot=toast]'); if (!t) return null;"
    # Behind a modal sheet the whole app (toast included) is dimmed; nothing to judge there.
    " if (document.querySelector('[data-slot=sheet-content]')) return null;"
    " const a = t.getBoundingClientRect();"
    " const meets = (b) => b.width && b.height && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;"
    " const covers = [...document.querySelectorAll('[data-slot=workspace-body], [data-slot=voice-dock], [data-slot=approval],"
    " [data-slot=transcript-panel], [data-slot=workspace-title], [data-slot=workspace-header] [data-slot=badge],"
    " [data-slot=workspace-header] > button, [data-slot=sidebar]')].filter(e => meets(e.getBoundingClientRect()))"
    ".map(e => e.dataset.slot);"
    " const overflow = [...t.querySelectorAll('[data-slot]')].filter(e => { const r = e.getBoundingClientRect();"
    " return r.width > 2 && (r.right > a.right + 1 || r.left < a.left - 1); }).map(e => e.dataset.slot);"
    " if (overflow.length) covers.push('overflows: ' + overflow.join(' '));"
    " for (const e of t.querySelectorAll('button')) { const r = e.getBoundingClientRect();"
    " if (!e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2))) covers.push('unreachable button'); }"
    " return {width: Math.round(a.width), height: Math.round(a.height), covers}; })()"
)


def shot(name: str) -> None:
    page.shot(name)
    report["shots"][name] = {"audit": page.js(AUDIT), "layout": page.js(OVERFLOW), "dock": page.js(OVERLAP), "contrast": page.js(CONTRAST), "toast": page.js(TOAST), "pixels": page.js(PIXELS), "approval": page.js(APPROVAL)}


def button(text: str) -> str:
    return (
        "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === "
        f"{json.dumps(text)} || b.getAttribute('aria-label') === {json.dumps(text)})"
    )


def has(expression: str) -> bool:
    return bool(page.js(f"!!({expression})"))


def wait(expression: str, seconds: float = 15.0) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if has(expression):
            return
        time.sleep(0.15)
    raise SystemExit(f"timed out waiting for {expression}: {page.js('document.body.innerText.slice(0, 300)')}")


def both(name: str) -> None:
    for value in ("dark", "light"):
        theme(value)
        shot(f"{name}-{value}")


def nav(name: str) -> None:
    page.js(
        "[...document.querySelectorAll('[data-slot=sidebar-menu-button]')]"
        f".find(b => b.querySelector('[data-slot=nav-label]')?.textContent === {json.dumps(name)}).click(); 1"
    )
    time.sleep(0.5)


def click(label: str) -> None:
    page.js(button(label) + ".click(); 1")
    time.sleep(0.4)


def command(scope: str, text_: str) -> None:
    page.js(f"document.querySelector('{scope} input').focus(); 1")
    page.call("Input.insertText", text=text_)
    page.key("Enter", 13, "\r")
    wait("document.querySelector('[role=alertdialog]')")
    time.sleep(0.4)


def approve() -> None:
    click("İzin ver")
    wait("!document.querySelector('[role=alertdialog]')")


def panel_width() -> int:
    return page.js("Math.round(document.querySelector('[data-slot=transcript-panel]')?.getBoundingClientRect().width ?? 0)")


def answer_emotion_question() -> None:
    """Skipping onboarding leaves the one-time emotion question: save it with both off."""
    time.sleep(0.5)
    page.js("[...document.querySelectorAll('[role=dialog] button')].find(b => b.textContent.trim() === 'Kaydet')?.click(); 1")
    time.sleep(0.5)


page.call("Page.enable")
page.call(
    "Page.addScriptToEvaluateOnNewDocument",
    source="window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective));",
)
viewport(1280, 800)
page.js("localStorage.clear(); 1")
page.call("Page.reload")
wait("document.querySelector('.splash')")
time.sleep(0.35)
shot("00-splash")

wait("document.querySelector('.onboarding')")
time.sleep(0.4)
both("01-onboarding")
for _ in range(3):
    page.click(button("İleri"))
both("02-onboarding-consent")
page.click(button("Kuruluma geç"))
wait("document.querySelector('input[type=password]')")
report["credential_status"] = page.js("window.__TAURI_INTERNALS__.invoke('credential_status')")
both("02b-api-key")
page.js("document.querySelector('[data-page=sub] .btn-ghost').click(); 1")
wait("[...document.querySelectorAll('article')].some(a => /fake/i.test(a.textContent))", 40)
time.sleep(0.5)
both("03-models")
page.js(
    "[...document.querySelectorAll('article')].find(a => /fake/i.test(a.textContent))"
    ".querySelector('.btn-primary').click(); 1"
)
wait("document.querySelector('[data-page=garage]')")
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
answer_emotion_question()
time.sleep(0.5)
both("04-garage")
click("Kenar çubuğunu daralt")
both("04c-garage-collapsed")
click("Kenar çubuğunu aç")

report["fonts"] = page.js("document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family))")
click("Oturumu başlat")
wait(button("Oturumu bitir"))
time.sleep(0.6)
both("04b-session-open")
click("Transkript paneli")
wait("document.querySelector('[data-slot=transcript-panel]')")
both("04d-garage-panel")

# Resize the panel by dragging its handle.
before = panel_width()
handle = page.js("(() => { const r = document.querySelector('[data-slot=resizable-handle]').getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + 300}; })()")
page.call("Input.dispatchMouseEvent", type="mouseMoved", **handle)
page.call("Input.dispatchMouseEvent", type="mousePressed", button="left", clickCount=1, buttons=1, **handle)
for step in range(1, 9):
    page.call("Input.dispatchMouseEvent", type="mouseMoved", button="left", buttons=1, x=handle["x"] - step * 12, y=handle["y"])
    time.sleep(0.03)
report["adopted_stylesheets_while_dragging"] = page.js("document.adoptedStyleSheets.length")
page.call("Input.dispatchMouseEvent", type="mouseReleased", button="left", clickCount=1, x=handle["x"] - 96, y=handle["y"])
time.sleep(0.5)
report["panel_resize"] = {"before": before, "after": panel_width(), "stored": page.js("JSON.parse(localStorage.getItem('relay.layout.v1')).panelWidth")}

theme("dark")
command("[data-slot=transcript-panel]", "görev ekle: Su içmek")
both("05-approval")
theme("dark")
# Watch the orb from inside the page: the fake reply audio is short.
page.js(
    "window.__orb = []; window.__t = setInterval(() => {"
    " const o = document.querySelector('[data-slot=orb]'); const w = document.querySelector('[data-slot=waveform]');"
    " if (o) window.__orb.push(o.dataset.state + ':' + w.dataset.active); }, 40); 1"
)
approve()
try:
    wait("document.querySelector('[data-slot=orb]')?.dataset.state === 'speaking'", 6)
    shot("06-speaking-dark")
except SystemExit:
    pass
time.sleep(1.0)
report["speaking_waveform_active"] = page.js("clearInterval(window.__t), [...new Set(window.__orb)].join(' ')")
# The toast lasts 5 s: one picture, then use its action while it is still there.
wait("document.querySelector('[data-slot=toast-action]')")
theme("dark")
shot("06b-toast-dark")
page.js("document.querySelector('[data-slot=toast-action]').click(); 1")
time.sleep(0.4)
report["toast_action_opened_tasks"] = page.js("document.querySelector('[data-slot=workspace-title]').textContent")
both("07-tasks")
report["tasks_listed"] = page.js("[...document.querySelectorAll('[data-slot=task-title]')].map(e => e.textContent.trim())")
nav("Konuşmalar")
both("07b-conversations")
report["panel_on_conversations"] = has("document.querySelector('[data-slot=transcript-panel]')")
nav("Etkinlik")
both("08-activity")
nav("Ayarlar")
both("09-settings")
page.js("document.querySelector('[data-page=settings]').scrollTo(0, 100000); 1")
both("10-settings-end")
report["session_active_after_pages"] = has(button("Oturumu bitir"))

# An approval requested from the panel stays on screen while the user is on Settings.
command("[data-slot=transcript-panel]", "görev ekle: Raporu gönder")
nav("Etkinlik")
nav("Ayarlar")
both("05b-approval-on-settings")
approve()
nav("Garaj")
viewport(1920, 1080)
both("16-wide-1920")

viewport(960, 640)
report["workspace_width_at_960"] = page.js("Math.round(document.querySelector('[data-slot=workspace]').getBoundingClientRect().width)")
LAYOUT = (
    "(() => { const p = [...document.querySelectorAll('[data-slot=transcript-panel]')].find(e => !e.closest('[data-slot=sheet-content]'));"
    " const w = document.querySelector('[data-slot=workspace]').getBoundingClientRect().width;"
    " const s = document.querySelector('[data-slot=vehicle-stage]');"
    " return {docked: !!p, workspace: Math.round(w), panel: p ? Math.round(p.getBoundingClientRect().width) : 0,"
    " stage: s ? Math.round(s.getBoundingClientRect().width) : 0,"
    " sidebar: Math.round(document.querySelector('[data-slot=sidebar]')?.getBoundingClientRect().width ?? 0)}; })()"
)
report["sweep"] = {}
for width in (960, 1024, 1099, 1100, 1200, 1280, 1366, 1920):
    viewport(width, 700)
    time.sleep(0.5)
    report["sweep"][f"{width}"] = page.js(LAYOUT)
    if width >= 1100:
        # Same window with the other sidebar state.
        page.key_ctrl_b()
        time.sleep(0.6)
        report["sweep"][f"{width} other-sidebar"] = page.js(LAYOUT)
        page.key_ctrl_b()
        time.sleep(0.6)
viewport(960, 640)
click("Transkript paneli")
wait("document.querySelector('[data-slot=sheet-content]')")
theme("dark")
shot("11b-min-window-sheet-dark")
page.js(button("Transkript paneli kapat").replace("Transkript paneli kapat", "Transkript panelini kapat") + ".click(); 1")
wait("!document.querySelector('[data-slot=sheet-content]')")
for label, width, height, scale in (("11-min-window", 960, 640, 1.0), ("12-dpi200", 960, 540, 2.0), ("13-narrow-dpi200", 683, 384, 2.0)):
    viewport(width, height, scale)
    both(label)

# Narrow window: the transcript is a sheet; an arriving approval closes it.
viewport(683, 600, 2.0)
theme("dark")
if not has("document.querySelector('[data-slot=sheet-content]')"):
    click("Transkript paneli")
wait("document.querySelector('[data-slot=sheet-content]')")
shot("17-sheet-transcript-dark")
command("[data-slot=sheet-content]", "görev ekle: Toplantı notlarını gönder")
report["sheet_closed_by_approval"] = not has("document.querySelector('[data-slot=sheet-content]')")
shot("17b-approval-narrow-dark")
viewport(683, 384, 2.0)
shot("17c-approval-narrow-short-dark")
viewport(960, 640)
both("14-approval-min-window")
approve()
wait("document.querySelector('[data-slot=toast]')")
report["sheet_stays_closed_after_approval"] = not has("document.querySelector('[data-slot=sheet-content]')")
both("14b-toast-min-window")
viewport(683, 600, 2.0)
theme("dark")
shot("15-toast-narrow-dark")
click("Kenar çubuğunu aç")
time.sleep(0.4)
shot("18-sidebar-sheet-dark")

report["violations"] = page.js("window.__v")
(OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

dock = {n: d["dock"] for n, d in report["shots"].items() if d["dock"] and (d["dock"]["overlap"] or d["dock"]["clipped"] or d["dock"]["cut"] or not d["dock"]["controlReachable"])}
approvals = {n: d["approval"] for n, d in report["shots"].items() if d["approval"]}
low = {n: d["contrast"]["low"] for n, d in report["shots"].items() if d["contrast"]["low"] and not n.startswith("00-")}
lowest = min(d["contrast"]["min"] for n, d in report["shots"].items() if not n.startswith("00-"))
offenders = {n: d["audit"]["offenders"] for n, d in report["shots"].items() if d["audit"]["offenders"]}
layout = {n: d["layout"] for n, d in report["shots"].items() if d["layout"]["outside"] or d["layout"]["pageScrollX"]}
canvas = [(n, k, v) for n, d in report["shots"].items() for k, v in d["pixels"].items()]
toasts = {n: d["toast"] for n, d in report["shots"].items() if d["toast"]}
print(json.dumps(
    {
        "shots": len(report["shots"]),
        "elements_audited": sum(d["audit"]["checked"] for d in report["shots"].values()),
        "colour_offenders": offenders,
        "canvas_coloured": [(n, k, v["coloured"]) for n, k, v in canvas if v["coloured"]],
        "low_contrast": low,
        "lowest_text_contrast": lowest,
        "layout_issues": layout,
        "dock_issues": dock,
        "approval_shots": len(approvals),
        "approval_unreachable": {n: a for n, a in approvals.items() if not a["reachable"] or a["buttons"] != 2 or not a["summary"]},
        "toast_shots": len(toasts),
        "toast_covering": {n: t for n, t in toasts.items() if t["covers"]},
        "violations": report["violations"],
        "fonts": sorted(set(report["fonts"])),
        "credential_status": report["credential_status"],
        "panel_resize": report["panel_resize"],
        "adopted_stylesheets_while_dragging": report["adopted_stylesheets_while_dragging"],
        "panel_on_conversations": report["panel_on_conversations"],
        "toast_action_opened": report["toast_action_opened_tasks"],
        "tasks_listed": report["tasks_listed"],
        "session_active_after_pages": report["session_active_after_pages"],
        "workspace_width_at_960": report["workspace_width_at_960"],
        "sweep": report["sweep"],
        "sweep_docked_too_narrow": {k: v for k, v in report["sweep"].items() if v["docked"] and v["workspace"] < 640},
        "sheet_closed_by_approval": report["sheet_closed_by_approval"],
        "sheet_stays_closed_after_approval": report["sheet_stays_closed_after_approval"],
        "speaking_waveform_active": report["speaking_waveform_active"],
    },
    indent=1,
    ensure_ascii=False,
))
