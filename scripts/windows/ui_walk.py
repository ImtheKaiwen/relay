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


# The voice dock must never be covered by the side panel, and its controls must be reachable.
OVERLAP = (
    "(() => { const d = document.querySelector('[data-slot=voice-dock]'),"
    " s = document.querySelector('[data-slot=dashboard-side]'); if (!d || !s) return null;"
    " const a = d.getBoundingClientRect(), b = s.getBoundingClientRect();"
    " const overlap = a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;"
    " const clipped = d.scrollHeight > d.clientHeight + 1;"
    " d.scrollIntoView({block: 'nearest'});"
    " const btn = d.querySelector('button'), r = btn.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);"
    " return {overlap, clipped, controlReachable: btn.contains(hit)}; })()"
)


def shot(name: str) -> None:
    page.shot(name)
    report["shots"][name] = {"audit": page.js(AUDIT), "layout": page.js(OVERFLOW), "dock": page.js(OVERLAP), "contrast": page.js(CONTRAST)}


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
page.click("document.querySelector('.onboarding .btn-primary')")
wait("document.querySelector('input[type=password]')")
report["credential_status"] = page.js("window.__TAURI_INTERNALS__.invoke('credential_status')")
both("02b-api-key")
page.js("document.querySelector('.page .btn-ghost').click(); 1")
wait("[...document.querySelectorAll('strong')].some(e => /Fake|test/i.test(e.textContent))", 40)
time.sleep(0.5)
both("03-models")
page.js(
    "[...document.querySelectorAll('article')].find(a => /fake/i.test(a.textContent))"
    ".querySelector('.btn-primary').click(); 1"
)
wait("document.querySelector('[data-slot=dashboard]')")
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
time.sleep(0.5)
both("04-dashboard")

page.click(button("Oturumu başlat"))
wait(button("Oturumu bitir"))
page.click("[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.startsWith('Transkript'))")
page.js("document.querySelector('[data-slot=tabs-content] input').focus(); 1")
page.call("Input.insertText", text="görev ekle: Su içmek")
page.key("Enter", 13, "\r")
wait("document.querySelector('[role=alertdialog]')")
time.sleep(0.3)
both("05-approval")

theme("dark")
# Watch the orb from inside the page: the fake reply audio is short.
page.js(
    "window.__orb = []; window.__t = setInterval(() => {"
    " const o = document.querySelector('[data-slot=orb]'); const w = document.querySelector('[data-slot=waveform]');"
    " if (o) window.__orb.push(o.dataset.state + ':' + w.dataset.active); }, 40); 1"
)
page.click(button("Yalnız bu kez izin ver"))
wait("!document.querySelector('[role=alertdialog]')")
try:
    wait("document.querySelector('[data-slot=orb]')?.dataset.state === 'speaking'", 6)
    shot("06-speaking-dark")
    report["speaking_status"] = page.js("document.querySelector('.orb-status').textContent")
except SystemExit:
    pass
time.sleep(1.0)
report["speaking_waveform_active"] = page.js(
    "clearInterval(window.__t), [...new Set(window.__orb)].join(' ')"
)
page.click("[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.startsWith('Görevler'))")
time.sleep(0.3)
both("07-tasks")
report["tasks_in_panel"] = page.js(
    "[...document.querySelectorAll('[data-slot=task-list] li')].map(li => li.textContent.trim())"
)
page.click("[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.startsWith('Etkinlik'))")
both("08-activity")

page.click(button("Ayarlar"))
wait("document.querySelector('h1')")
time.sleep(0.5)
both("09-settings")
page.js("document.querySelector('.page').scrollTo(0, 100000); 1")
both("10-settings-end")
report["session_still_active_after_settings"] = has(button("Oturum sürüyor"))
page.js("(() => { const b = " + button("Oturum sürüyor") + "; if (b) b.click(); return 1; })()")
wait("document.querySelector('[data-slot=dashboard]')")

for label, width, height, scale in (("11-min-window", 960, 640, 1.0), ("12-dpi200", 960, 540, 2.0), ("13-narrow-dpi200", 683, 384, 2.0)):
    viewport(width, height, scale)
    theme("dark")
    shot(f"{label}-dark")
    theme("light")
    shot(f"{label}-light")

report["violations"] = page.js("window.__v")
(OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

dock = {n: d["dock"] for n, d in report["shots"].items() if d["dock"] and (d["dock"]["overlap"] or d["dock"]["clipped"] or not d["dock"]["controlReachable"])}
low = {n: d["contrast"]["low"] for n, d in report["shots"].items() if d["contrast"]["low"] and not n.startswith("00-")}
lowest = min(d["contrast"]["min"] for n, d in report["shots"].items() if not n.startswith("00-"))
offenders = {n: d["audit"]["offenders"] for n, d in report["shots"].items() if d["audit"]["offenders"]}
layout = {n: d["layout"] for n, d in report["shots"].items() if d["layout"]["outside"] or d["layout"]["pageScrollX"]}
print(json.dumps(
    {
        "shots": len(report["shots"]),
        "elements_audited": sum(d["audit"]["checked"] for d in report["shots"].values()),
        "colour_offenders": offenders,
        "low_contrast": low,
        "lowest_text_contrast": lowest,
        "layout_issues": layout,
        "dock_issues": dock,
        "violations": report["violations"],
        "credential_status": report["credential_status"],
        "tasks_in_panel": report["tasks_in_panel"],
        "speaking_waveform_active": report["speaking_waveform_active"],
        "session_active_after_settings": report["session_still_active_after_settings"],
    },
    indent=1,
    ensure_ascii=False,
))
