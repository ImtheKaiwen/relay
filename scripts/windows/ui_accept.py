"""Acceptance checks of the packaged app's workspace: keyboard, notifications and session lifecycle.

Same preconditions as ui_walk.py (TEST-identifier build, debug port 9334, fake scripted provider):
    uv run --project services/relay-runtime python scripts/windows/ui_accept.py <out-dir>

Key presses are real CDP input events. The session is judged by what the UI actually sends to the
runtime: the WebSocket is observed for session.start / session.stop. The microphone is never opened.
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
# Reuse the page driver and helpers; stop before the walk itself starts.
exec(compile(_walk[: _walk.index('page.call("Page.enable")\npage.call(')], "ui_walk.py", "exec"), _ns)  # noqa: S102
page, viewport, click, nav, wait, has, button = (_ns[k] for k in ("page", "viewport", "click", "nav", "wait", "has", "button"))
OUT = Path(sys.argv[1])

results: dict[str, Any] = {}
failures: list[str] = []


def check(name: str, ok: bool, detail: Any = None) -> None:
    results[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        failures.append(name)


def key(name: str, code: int, text: str = "", shift: bool = False) -> None:
    extra: dict[str, Any] = {"modifiers": 8} if shift else {}
    down = {**extra, **({"text": text} if text else {})}
    page.call("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", key=name, code=name, windowsVirtualKeyCode=code, **down)
    page.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=name, windowsVirtualKeyCode=code, **extra)
    time.sleep(0.15)


def tab(shift: bool = False) -> None:
    key("Tab", 9, shift=shift)


def enter() -> None:
    key("Enter", 13, "\r")


def escape() -> None:
    key("Escape", 27)


FOCUSED = (
    "(() => { const e = document.activeElement; if (!e || e === document.body) return null;"
    " const s = getComputedStyle(e);"
    " return {name: e.getAttribute('aria-label') || (e.textContent || '').trim().slice(0, 40), slot: e.dataset.slot || '',"
    " dock: !!e.closest('[data-slot=voice-dock]'), sheet: !!e.closest('[data-slot=sheet-content]'),"
    " toast: !!e.closest('[data-slot=toast-viewport]'),"
    " ring: s.outlineStyle !== 'none' || s.boxShadow !== 'none'}; })()"
)


def focused() -> dict[str, Any]:
    return page.js(FOCUSED) or {"name": "", "slot": "", "dock": False, "sheet": False, "toast": False, "ring": False}


INTERACTIVE = {"button", "link", "textbox", "combobox", "checkbox", "radio", "tab", "menuitem", "switch", "separator"}


def unnamed() -> list[str]:
    """Controls in Chromium's accessibility tree that have no accessible name."""
    nodes = page.call("Accessibility.getFullAXTree").get("nodes", [])
    missing = []
    for node in nodes:
        role = node.get("role", {}).get("value", "")
        if node.get("ignored") or role not in INTERACTIVE:
            continue
        if not str(node.get("name", {}).get("value", "")).strip():
            missing.append(role)
    return missing


def command(text: str) -> None:
    page.js("[...document.querySelectorAll('input')].find(i => i.getAttribute('aria-label')?.startsWith('Test komutu') && i.offsetParent).focus(); 1")
    page.call("Input.insertText", text=text)
    enter()
    wait("document.querySelector('[role=alertdialog]')")
    time.sleep(0.3)


def tasks_count() -> int:
    return page.js("Number(document.querySelector('[data-slot=sidebar-menu-badge]')?.textContent || 0)")


def title() -> str:
    return page.js("document.querySelector('[data-slot=workspace-title]').textContent")


def sheet_open() -> bool:
    return has("document.querySelector('[data-slot=sheet-content]')")


def docked() -> bool:
    return has("[...document.querySelectorAll('[data-slot=transcript-panel]')].some(e => !e.closest('[data-slot=sheet-content]'))")


# ------------------------------------------------------------------ set up a free test session
page.call("Page.enable")
page.call("Accessibility.enable")
page.call(
    "Page.addScriptToEvaluateOnNewDocument",
    source=(
        "window.__v=[];document.addEventListener('securitypolicyviolation',e=>window.__v.push(e.effectiveDirective));"
        "window.__sent=[];const s=WebSocket.prototype.send;WebSocket.prototype.send=function(d){"
        "if(typeof d==='string'){const m=/\"type\":\\s*\"(session\\.[a-z_]+)\"/.exec(d);if(m)window.__sent.push(m[1]);}"
        "return s.call(this,d);};"
    ),
)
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
wait(button("Oturumu başlat") + " && !" + button("Oturumu başlat") + ".disabled", 40)
_ns["answer_emotion_question"]()
click("Oturumu başlat")
wait(button("Oturumu bitir"))
page.js("window.__garage = document.querySelector('[data-page=garage]'); 1")

# ------------------------------------------------------------------ session across sizes, pages, panels
names: dict[str, list[str]] = {}
pages = ("Görevler", "Konuşmalar", "Etkinlik", "Ayarlar", "Garaj")
for width, height in ((1920, 1080), (1280, 800), (1100, 700), (960, 640), (683, 600), (960, 640)):
    viewport(width, height)
    time.sleep(0.4)
    if width >= 768:
        for name in pages:
            nav(name)
        key_before = page.js("document.querySelector('[data-slot=sidebar]').dataset.state")
        page.key_ctrl_b()
        time.sleep(0.4)
        page.key_ctrl_b()
        time.sleep(0.4)
        check(f"sidebar toggles back at {width}", page.js("document.querySelector('[data-slot=sidebar]').dataset.state") == key_before)
    names[f"garage {width}"] = unnamed()
check("session survives six sizes and every page", page.js("window.__sent.join()") == "session.start", page.js("window.__sent"))
check("garage page is never remounted", page.js("window.__garage.isConnected && window.__garage === document.querySelector('[data-page=garage]')"))
nav("Görevler")
check("hidden garage stays mounted", page.js("window.__garage.hidden && window.__garage.isConnected"))
nav("Garaj")

# ------------------------------------------------------------------ minimum window (tauri.conf.json: 960x640)
viewport(960, 640)
check("minimum window: sidebar is the icon rail", page.js("document.querySelector('[data-slot=sidebar]').dataset.state") == "collapsed")
check("minimum window: workspace keeps the width", page.js("document.querySelector('[data-slot=workspace]').getBoundingClientRect().width") >= 640)
check("minimum window: nothing scrolls sideways", not has("document.documentElement.scrollWidth > innerWidth"))

# Transcript sheet: keyboard in, Escape out, focus returns; resizing while open closes it.
page.js(button("Transkript paneli") + ".focus(); 1")
enter()
wait("document.querySelector('[data-slot=sheet-content]')")
check("sheet takes the focus", focused()["sheet"], focused())
check("sheet controls are named", not unnamed(), unnamed())
escape()
wait("!document.querySelector('[data-slot=sheet-content]')")
check("focus returns to the panel button", focused()["name"] == "Transkript paneli", focused())
click("Transkript paneli")
viewport(1280, 800)
time.sleep(0.6)
check("growing the window closes the sheet", not sheet_open())
if not docked():
    click("Transkript paneli")
check("wide window docks the panel", docked())
check("docked panel is not modal (dock stays clickable)", page.js(
    "(() => { const b = " + button("Sözünü kes") + "; const r = b.getBoundingClientRect();"
    " return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()"
))
viewport(960, 640)
time.sleep(0.6)
check("shrinking does not open a sheet by itself", not sheet_open() and not docked())

# Narrow window: the sidebar is a sheet.
viewport(683, 600)
time.sleep(0.4)
page.js(button("Kenar çubuğunu aç") + ".focus(); 1")
enter()
wait("document.querySelector('[data-slot=sheet-content]')")
check("sidebar sheet takes the focus", focused()["sheet"], focused())
escape()
wait("!document.querySelector('[data-slot=sheet-content]')")
check("focus returns to the sidebar button", focused()["name"] == "Kenar çubuğunu aç", focused())

# ------------------------------------------------------------------ voice dock by keyboard
viewport(960, 640)
page.js("document.activeElement?.blur(); 1")
reached: list[str] = []
rings: list[bool] = []
for _ in range(40):
    tab()
    state = focused()
    if state["dock"]:
        reached.append(state["name"])
        rings.append(state["ring"])
wanted = {"Mikrofonu aç", "Sözünü kes", "Oturumu bitir"}
check("every enabled dock control is reachable with Tab", wanted <= set(reached), sorted(set(reached)))
check("focused dock controls show a focus ring", bool(rings) and all(rings))

# ------------------------------------------------------------------ approval by keyboard
nav("Konuşmalar")
before = tasks_count()
command("görev ekle: Reddedilecek görev")
names["approval"] = unnamed()
check("approval focuses Reddet", focused()["name"] == "Reddet", focused())
check("focus ring on the approval", focused()["ring"])
tab()
check("Tab reaches İzin ver", focused()["name"] == "İzin ver", focused())
tab(shift=True)
check("Shift+Tab returns to Reddet", focused()["name"] == "Reddet", focused())
escape()
wait("!document.querySelector('[role=alertdialog]')")
time.sleep(0.8)
check("Esc denies: no task is added", tasks_count() == before, {"before": before, "after": tasks_count()})
check("a denial raises no success notification", not has("document.querySelector('[data-slot=toast]')"))

# An approval arriving while the transcript sheet is open: sheet closes, the card gets the focus.
nav("Garaj")
click("Transkript paneli")
wait("document.querySelector('[data-slot=sheet-content]')")
command("görev ekle: Panelden istek")
time.sleep(0.5)
check("an approval closes the sheet", not sheet_open())
check("and takes the focus on Reddet", focused()["name"] == "Reddet", focused())
enter()  # Reddet
wait("!document.querySelector('[role=alertdialog]')")
check("Enter on the focused Reddet denies", tasks_count() == before, {"before": before, "after": tasks_count()})
nav("Konuşmalar")

# ------------------------------------------------------------------ several notifications, keyboard only
for index, text in enumerate(("Birinci görev", "İkinci görev")):
    command(f"görev ekle: {text}")
    tab()
    enter()  # İzin ver
    wait("!document.querySelector('[role=alertdialog]')")
    wait(f"document.querySelectorAll('[data-slot=toast]').length >= {index + 1}")
visible = "[...document.querySelectorAll('[data-slot=toast]')].filter(e => e.offsetParent !== null || e.getClientRects().length)"
check("two notifications are kept", page.js("document.querySelectorAll('[data-slot=toast]').length") == 2)
check("only the newest is shown, with +1", page.js(f"{visible}.length === 1 && {visible}[0].textContent.includes('İkinci görev') && {visible}[0].textContent.includes('+1')"))
check("notification list is announced in Turkish", has("document.querySelector('[aria-label=\"Bildirimler (F8)\"]')"))
names["toast"] = unnamed()
key("F8", 119)
check("F8 moves the focus to the notifications", focused()["toast"], focused())


def tab_to(slot: str) -> bool:
    for _ in range(8):
        tab()
        if focused()["slot"] == slot:
            return True
    return False


check("Tab reaches the close button", tab_to("toast-close"), focused())
enter()
time.sleep(0.5)
check("closing the newest reveals the older one", page.js(f"{visible}.length === 1 && {visible}[0].textContent.includes('Birinci görev')"))
key("F8", 119)
check("Tab reaches the action", tab_to("toast-action"), focused())
check("focus ring on the action", focused()["ring"])
enter()
time.sleep(0.5)
check("Enter on the action opens Tasks", title() == "Görevler", title())

# ------------------------------------------------------------------ names, wording, session, CSP
for name in pages:
    nav(name)
    names[f"page {name}"] = unnamed()
    text = page.js("document.body.innerText")
    check(f"wording on {name}", not page.js("/(^|[^\\p{L}])(Sen|iznin)(?![\\p{L}])/u.test(document.body.innerText)"), text[:120])
check("every control has an accessible name", not any(names.values()), {k: v for k, v in names.items() if v})
check("one session from start to end", page.js("window.__sent.filter(t => t !== 'session.input_text').join()") == "session.start", page.js("window.__sent"))
check("the session is still active", has(button("Oturumu bitir")))
check("no CSP violation", page.js("window.__v") == [], page.js("window.__v"))
click("Oturumu bitir")
wait(button("Oturumu başlat"))
check("ending the session sends one stop", page.js("window.__sent.filter(t => t === 'session.stop').length") == 1)

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "accept.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"{len(results) - len(failures)}/{len(results)} checks passed")
for name in failures:
    print("FAIL", name, json.dumps(results[name]["detail"], ensure_ascii=False)[:300])
sys.exit(1 if failures else 0)
