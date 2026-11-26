"""What does the RELEASE content security policy allow a 3D loader to do? Measured, not assumed.

Run against a TEST-identifier build with the debug port (see ui_walk.py):
    uv run --project services/relay-runtime python scripts/windows/csp_vehicle_probe.py <out.json>

Each experiment runs inside the packaged page. `allowUnsafeEvalBlockedByCSP` is false, so the
DevTools evaluation gets no exemption for WebAssembly compilation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
_probe = (HERE / "csp_probe.py").read_text(encoding="utf-8")
_ns: dict[str, Any] = {"__name__": "probe_lib"}
out = Path(sys.argv[1])
sys.argv = ["csp_vehicle", str(out.parent)]
exec(compile(_probe[: _probe.index("BUTTON = ")], "csp_probe.py", "exec"), _ns)  # noqa: S102
page = _ns["Page"]()

EXPERIMENTS = r"""
(async () => {
  const seen = [];
  const listen = (e) => seen.push(e.effectiveDirective + ' ' + (e.blockedURI || '').slice(0, 12));
  document.addEventListener('securitypolicyviolation', listen);
  const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=='), c => c.charCodeAt(0));
  const blob = () => new Blob([png], {type: 'image/png'});
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  const image = (url) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(`loaded ${i.width}x${i.height}`); i.onerror = () => no(new Error('image error')); i.src = url; });
  const worker = (url) => new Promise((ok, no) => { try { const w = new Worker(url); w.onmessage = () => { w.terminate(); ok('worker ran'); }; w.onerror = (e) => no(new Error('worker error')); setTimeout(() => no(new Error('worker silent')), 1500); } catch (e) { no(e); } });
  const wasm = new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0]);
  const results = {};
  const run = async (name, fn) => {
    const before = seen.length;
    try { results[name] = {ok: true, detail: String(await fn())}; }
    catch (e) { results[name] = {ok: false, detail: `${e.name}: ${e.message}`.slice(0, 140)}; }
    await wait(60);
    results[name].violations = seen.slice(before);
  };
  await run('img blob: URL (GLTFLoader default for embedded textures)', () => image(URL.createObjectURL(blob())));
  await run('fetch blob: URL (ImageBitmapLoader path)', async () => (await (await fetch(URL.createObjectURL(blob()))).arrayBuffer()).byteLength);
  await run('createImageBitmap(Blob) without a URL', async () => { const b = await createImageBitmap(blob()); return `${b.width}x${b.height}`; });
  await run('img data: URL', () => image('data:image/png;base64,' + btoa(String.fromCharCode(...png))));
  await run('fetch data: URL', async () => (await (await fetch('data:application/octet-stream;base64,AAAA')).arrayBuffer()).byteLength);
  await run('Web Worker from blob: (Draco/KTX2/Meshopt workers)', () => worker(URL.createObjectURL(new Blob(['postMessage(1)'], {type: 'text/javascript'}))));
  await run('WebAssembly.compile (Draco/Meshopt/Basis decoders)', async () => { await WebAssembly.compile(wasm); return 'compiled'; });
  await run('WebAssembly.instantiate', async () => { await WebAssembly.instantiate(wasm); return 'instantiated'; });
  await run('fetch an external host', async () => (await fetch('https://example.com/model.glb', {mode: 'no-cors'})).type);
  await run('WebGL2 context', () => { const c = document.createElement('canvas').getContext('webgl2'); if (!c) throw new Error('no webgl2'); const d = c.getExtension('WEBGL_debug_renderer_info'); return d ? c.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'ok'; });
  document.removeEventListener('securitypolicyviolation', listen);
  return results;
})()
"""

result = page.call(
    "Runtime.evaluate",
    expression=EXPERIMENTS,
    awaitPromise=True,
    returnByValue=True,
    allowUnsafeEvalBlockedByCSP=False,
)
if "exceptionDetails" in result:
    raise SystemExit(result["exceptionDetails"]["exception"]["description"])
values = result["result"]["value"]
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(values, indent=2), encoding="utf-8")
for name, value in values.items():
    print(("ALLOWED " if value["ok"] else "BLOCKED ") + name, "|", value["detail"], "|", ", ".join(value["violations"]))
