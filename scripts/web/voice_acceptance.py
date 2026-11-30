"""Browser acceptance of the web stack with spoken (synthetic) Turkish and the real 3D car.

    synthetic speech (WAV) -> browser audio -> Relay's capture worklet -> WSS -> backend
    -> provider -> agent -> vehicle.command -> VehicleController -> the 3D model moves

The browser is headless Edge. ``getUserMedia`` is replaced by a Web Audio source that plays
the clips, so no microphone and no permission prompt are involved: this is NOT a physical
microphone test. What passes is judged by the car's pose and lamps and by the app's own events,
never by what the model says.

    # free dry run (scripted provider; the words are also typed, since it cannot hear)
    uv run python ../../scripts/web/voice_acceptance.py --url https://localhost:8443 \
        --code <access code> --clips <dir> --provider fake --out <dir>
    # PAID: only with an approved budget; the key stays on the server side
    ... --provider gpt-live-1 --budget-usd 2.00 --spent-file <file>

Output (transcripts of the synthetic phrases, events, timings) stays outside the repository.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any

from websockets.sync.client import connect

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


PORT = _free_port()
L, R = "door.front_left", "door.front_right"
PROVIDERS = {
    "fake": ("fake-scripted", "fake-scripted-v1"),
    "gpt-live-1": ("openai-gpt-live-gateway", "gpt-live-1"),
    "gpt-live-1.1": ("openai-gpt-live-gateway", "gpt-live-1.1"),
    "gpt-realtime": ("openai-realtime-gateway", "gpt-realtime"),
}
# Observes the app's own socket: events it received and how much reply audio came back.
SPY = r"""
(() => {
  window.__ev = []; window.__audioFrames = 0; window.__csp = [];
  document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.effectiveDirective));
  const Native = WebSocket;
  window.WebSocket = class extends Native {
    constructor(...a) {
      super(...a);
      this.addEventListener('message', (m) => {
        if (typeof m.data !== 'string') { window.__audioFrames += 1; return; }
        try { const e = JSON.parse(m.data); if (e.type) window.__ev.push(e); } catch {}
      });
    }
  };
  let context, out;
  const ensure = async () => {
    if (context) return;
    context = new AudioContext(); out = context.createMediaStreamDestination();
    // A silent source keeps frames flowing between sentences, like an open microphone.
    const quiet = context.createConstantSource(); quiet.offset.value = 0; quiet.connect(out); quiet.start();
    await context.resume();
  };
  navigator.mediaDevices.getUserMedia = async () => { await ensure(); return out.stream; };
  window.__speak = async (b64) => {
    await ensure();
    const raw = atob(b64), n = raw.length / 2, clip = context.createBuffer(1, n, 16000), d = clip.getChannelData(0);
    for (let i = 0; i < n; i++) { let v = raw.charCodeAt(2*i) | (raw.charCodeAt(2*i+1) << 8); d[i] = (v > 32767 ? v - 65536 : v) / 32768; }
    const s = context.createBufferSource(); s.buffer = clip; s.connect(out); s.start();
    await new Promise(r => { s.onended = r; });
    return n / 16000;
  };
})()
"""


class Page:
    def __init__(self) -> None:
        for _ in range(100):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                page = next(t for t in targets if t.get("type") == "page")
                break
            except (OSError, StopIteration):
                time.sleep(0.2)
        else:
            raise SystemExit("the browser did not start")
        self.ws = connect(page["webSocketDebuggerUrl"], max_size=2**26)
        self.seq = 0

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv(timeout=60))
            if message.get("id") == self.seq:
                return message.get("result", {})

    def js(self, expression: str) -> Any:
        result = self.call("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"]["exception"]["description"])
        return result["result"].get("value")

    def wait(self, expression: str, seconds: float = 20) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            if self.js(f"!!({expression})"):
                return True
            time.sleep(0.15)
        return False

    def click(self, text: str) -> None:
        self.js(f"[...document.querySelectorAll('button')].find(b => b.textContent.trim() === {json.dumps(text)} || b.getAttribute('aria-label') === {json.dumps(text)}).click(); 1")
        time.sleep(0.4)


class Run:
    def __init__(self, page: Page, args: argparse.Namespace) -> None:
        self.page, self.args = page, args
        self.checks: dict[str, bool | None] = {}
        self.timings: list[dict[str, Any]] = []

    def check(self, name: str, ok: bool | None) -> None:
        self.checks[name] = ok
        if ok is False:
            print("      state:", self.canvas("pose"), "|", self.canvas("lights"), "|", self.canvas("view"))
        print(("SKIP " if ok is None else "PASS " if ok else "FAIL ") + name, flush=True)

    # ---- state of the real model
    def canvas(self, key: str) -> str:
        return self.page.js(f"document.querySelector('[data-slot=vehicle-canvas]')?.dataset.{key} ?? ''")

    def pose(self) -> dict[str, float]:
        return {k: float(v) for k, v in (item.split("=") for item in self.canvas("pose").split())}

    def lights(self) -> list[str]:
        return self.canvas("lights").split()

    def events(self, kind: str, since: int) -> list[dict[str, Any]]:
        return self.page.js(f"window.__ev.slice({since}).filter(e => e.type === {json.dumps(kind)}).map(e => e.payload)")

    def settle(self, limit: float = 60.0) -> None:
        """Parts move over many frames (software rendering is slow): wait until none is new."""
        end, previous = time.time() + limit, ""
        while time.time() < end:
            time.sleep(1.2)
            current = self.canvas("pose") + "|" + self.canvas("frames")
            if current == previous:
                return
            previous = current

    def mark(self) -> int:
        return int(self.page.js("window.__ev.length"))

    # ---- speaking
    def say(self, key: str, text: str, expect: str, timeout: float = 25) -> int:
        """Play the clip; wait for ``expect`` (an event type). Returns the event mark before it."""
        before = self.mark()
        with wave.open(str(Path(self.args.clips) / f"{key}.wav")) as handle:
            assert (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) == (16000, 1, 2)
            pcm = base64.b64encode(handle.readframes(handle.getnframes())).decode()
        self.page.js(f"window.__speak('{pcm}')")
        ended = time.time()
        if self.args.provider == "fake":
            self.type(text)
        got = self.page.wait(f"window.__ev.slice({before}).some(e => e.type === {json.dumps(expect)})", timeout)
        self.timings.append({"clip": key, "event": expect, "seen": got, "seconds_after_speech": round(time.time() - ended, 2)})
        time.sleep(2.5)  # let the reply finish
        self.settle()
        return before

    def type(self, text: str) -> None:
        self.page.js("document.querySelector('[data-slot=transcript-panel] form.composer input').focus(); 1")
        self.page.call("Input.insertText", text=text)
        for kind in ("keyDown", "keyUp"):
            extra = {"text": "\r"} if kind == "keyDown" else {}
            self.page.call("Input.dispatchKeyEvent", type=kind, key="Enter", windowsVirtualKeyCode=13, **extra)

    # ---- session
    def start(self) -> bool:
        if self.args.provider == "fake":
            self.page.click("Oturumu başlat")
        else:
            self.page.click("Canlı testi hazırla")
            self.page.wait("document.querySelector('[data-testid=live-test-consent]')")
            self.page.js(
                "(() => { const card = document.querySelector('[data-testid=live-test-consent]');"
                " const select = card.querySelector('select'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;"
                f" set.call(select, '{self.args.seconds}'); select.dispatchEvent(new Event('change', {{bubbles: true}}));"
                " card.querySelector('input[type=checkbox]').click(); return 1; })()"
            )
            time.sleep(0.5)
            self.page.click(f"Canlı testi başlat ({self.args.seconds} sn)")
        ready = self.page.wait("window.__ev.some(e => e.type === 'session.state' && ['ready','listening'].includes(e.payload.state))", 30)
        self.page.click("Mikrofonu aç")
        time.sleep(1.5)
        return ready


# A paid GPT-Live session is limited to 12 backend responses (about six tool requests) and
# every paid session to 120 s, so the scenarios are grouped to fit one session each.
GROUPS = {
    "all": ("merhaba", "surucu-ac", "yolcu-yari", "coklu", "far-kapat", "bagaj", "durum", "gorev"),
    "drive": ("merhaba", "surucu-ac", "yolcu-yari", "coklu"),
    "rest": ("far-kapat", "bagaj", "durum"),
    "task": ("merhaba", "gorev"),
    "drive-rest": ("merhaba", "surucu-ac", "yolcu-yari", "coklu", "far-kapat"),
    "rest-task": ("merhaba", "bagaj", "durum", "gorev"),
}


def scenarios(run: Run, car: bool, group: str) -> None:
    real = run.args.provider != "fake"
    wanted = GROUPS[group]

    def moved(name: str, predicate: Any) -> None:
        run.check(name, predicate() if car else None)

    if "merhaba" in wanted:
        before = run.say("merhaba", "merhaba", "transcript.delta" if real else "transcript.final")
        said = run.events("transcript.delta", before) + run.events("transcript.final", before)
        run.check("assistant transcript", any(e.get("speaker") == "assistant" for e in said))
        has_user = run.args.provider != "gpt-realtime"  # its input transcription is off by design
        run.check("user transcript", any(e.get("speaker") == "user" for e in said) if has_user else None)
        run.check("assistant audio", int(run.page.js("window.__audioFrames")) > 0)
    if "surucu-ac" in wanted:
        run.say("surucu-ac", "Sürücü kapısını aç.", "tool.completed")
        moved("driver door opens on the model", lambda: run.pose().get(L) == 100)
    if "yolcu-yari" in wanted:
        run.say("yolcu-yari", "Yolcu kapısını yüzde elli aç.", "tool.completed")
        moved("passenger door moves to 50 percent", lambda: 45 <= run.pose().get(R, 0) <= 55)
    if "coklu" in wanted:
        run.say("coklu", "İki kapıyı da aç, farları yak ve aracı önden göster.", "tool.completed")
        moved("one sentence, several commands", lambda: run.pose().get(L) == 100 and run.pose().get(R) == 100 and "headlights.low" in run.lights() and run.canvas("view") == "front")
    if "far-kapat" in wanted:
        run.say("far-kapat", "Farları söndür.", "tool.completed")
        moved("headlights go off", lambda: "headlights.low" not in run.lights())
    if "bagaj" in wanted:
        pose_before, lights_before = (run.pose(), run.lights()) if car else ({}, [])
        before = run.say("bagaj", "Bagajı aç.", "tool.completed" if not real else "transcript.delta")
        moved("an unsupported part changes nothing", lambda: run.pose() == pose_before and run.lights() == lights_before)
    if "durum" in wanted:
        before = run.say("durum", "Araç durumu nedir?", "tool.completed")
        run.check("status is read by a tool", any(e.get("tool_name") == "vehicle.status" for e in run.events("tool.completed", before)))
    if "gorev" in wanted:
        before = run.say("gorev", "görev ekle: Lastik basıncını kontrol et", "approval.requested")
        asked = run.events("approval.requested", before)
        run.check("a task asks for approval", bool(asked))
        if asked:
            run.check("nothing is saved before approval", not run.events("tool.completed", before))
            run.page.wait("document.querySelector('[role=alertdialog]')")
            run.page.click("İzin ver")
            run.check("approved task completes", run.page.wait(f"window.__ev.slice({before}).some(e => e.type === 'tool.completed' && e.payload.outcome === 'succeeded')", 20))
            time.sleep(3)
    if run.events("tool.completed", 0):
        run.check("every tool result went back to the provider", None if not real else any(e.get("stage") == "result_sent" for e in run.events("tool.stage", 0)))
    run.check("no error shown by the app", not [e for e in run.events("error.public", 0) if not e.get("recoverable")])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--url", required=True)
    parser.add_argument("--code", required=True)
    parser.add_argument("--clips", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--provider", choices=PROVIDERS, default="fake")
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--angle", default="swiftshader", help="d3d11 uses the GPU where there is one")
    parser.add_argument("--group", choices=GROUPS, default="all")
    parser.add_argument("--no-car", action="store_true", help="no vehicle model is mounted")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    provider_id, model_id = PROVIDERS[args.provider]
    profile = tempfile.mkdtemp(prefix="relay-edge-")
    browser = subprocess.Popen(
        [EDGE, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}", "--no-first-run",
         "--ignore-certificate-errors" if args.url.startswith("https://localhost") else "--no-default-browser-check",
         "--enable-unsafe-swiftshader", "--use-angle=" + args.angle, "--mute-audio",
         "--autoplay-policy=no-user-gesture-required", "--window-size=1366,850", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        page = Page()
        page.call("Page.enable")
        page.call("Page.addScriptToEvaluateOnNewDocument", source=SPY)
        page.call("Emulation.setDeviceMetricsOverride", width=1366, height=850, deviceScaleFactor=1, mobile=False)
        page.call("Page.navigate", url=args.url)
        run = Run(page, args)
        run.check("sign-in page served", page.wait("document.querySelector('.web-sign-in input')", 30))
        prefs = json.dumps({"theme": "dark", "onboardingCompleted": True, "emotionMode": "off", "emotionAsked": True,
                            "model": {"providerId": provider_id, "modelId": model_id}})
        page.js(f"localStorage.setItem('relay.preferences.v1', {json.dumps(prefs)}); 1")
        page.js("document.querySelector('.web-sign-in input').focus(); 1")
        page.call("Input.insertText", text=args.code)
        page.click("Giriş yap")
        run.check("signed in", page.wait("window.__ev.some(e => e.type === 'catalog.snapshot')", 30))
        car = not args.no_car
        if car:
            car = page.wait("Number(document.querySelector('[data-slot=vehicle-canvas]')?.dataset.frames ?? 0) > 0", 90)
            run.check("the 3D car is drawn", car)
        if not page.js("!!document.querySelector('[data-slot=transcript-panel]')"):
            page.click("Transkript paneli")
        run.check("session starts", run.start())
        scenarios(run, car, args.group)
        page.click("Oturumu bitir")
        run.check("session ends", page.wait("window.__ev.some(e => e.type === 'session.state' && e.payload.state === 'stopped')", 20))
        run.check("no CSP violation", page.js("window.__csp") == [])
        (out / "screen.png").write_bytes(base64.b64decode(page.call("Page.captureScreenshot", format="png")["data"]))
        report = {
            "provider": args.provider,
            "kind": "REAL provider, SYNTHETIC speech" if args.provider != "fake" else "SCRIPTED provider (mock), typed commands",
            "checks": run.checks,
            "timings": run.timings,
            "transcripts": run.events("transcript.final", 0)[:60],
            "assistant_deltas": "".join(e.get("text_delta", "") for e in run.events("transcript.delta", 0) if e.get("speaker") == "assistant")[:2000],
            "user_deltas": "".join(e.get("text_delta", "") for e in run.events("transcript.delta", 0) if e.get("speaker") == "user")[:2000],
        }
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        failed = [k for k, v in run.checks.items() if v is False]
        print(f"{sum(v is True for v in run.checks.values())} passed, {len(failed)} failed, {sum(v is None for v in run.checks.values())} not applicable")
        return 1 if failed else 0
    finally:
        # Edge starts child processes: end exactly this run's tree.
        subprocess.run(["taskkill", "/PID", str(browser.pid), "/T", "/F"], capture_output=True, check=False)
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
