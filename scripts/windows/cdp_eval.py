"""Evaluate JavaScript inside the running Relay WebView2 through its debug port (dev/QA tool).

    # start Relay with:  $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-debugging-port=9333'
    python scripts/windows/cdp_eval.py "document.title"
    python scripts/windows/cdp_eval.py @probe.js            # code from a file (async allowed)

Never grants permissions, never types secrets. Needs the ``websockets`` package (relay-runtime venv).
"""

from __future__ import annotations

import json
import sys
import urllib.request

from websockets.sync.client import connect

PORT = 9333
GESTURE = "--gesture" in sys.argv  # evaluate as if a user gesture happened (autoplay policy tests)


def evaluate(expression: str) -> object:
    targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
    page = next(t for t in targets if t.get("type") == "page")
    wrapped = f"(async () => JSON.stringify(await (async () => {{ return ({expression}); }})()))()"
    with connect(page["webSocketDebuggerUrl"], max_size=2**24) as ws:
        ws.send(
            json.dumps(
                {
                    "id": 1,
                    "method": "Runtime.evaluate",
                    "params": {
                        "expression": wrapped,
                        "awaitPromise": True,
                        "returnByValue": True,
                        "userGesture": GESTURE,
                    },
                }
            )
        )
        while True:
            message = json.loads(ws.recv())
            if message.get("id") == 1:
                result = message["result"]
                if "exceptionDetails" in result:
                    return {"error": result["exceptionDetails"].get("exception", {}).get("description")}
                value = result["result"].get("value")
                return json.loads(value) if isinstance(value, str) else value


if __name__ == "__main__":
    arg = [a for a in sys.argv[1:] if not a.startswith("--")][0]
    code = open(arg[1:], encoding="utf-8").read() if arg.startswith("@") else arg
    print(json.dumps(evaluate(code), indent=1, ensure_ascii=False))
