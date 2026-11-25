"""Save a PNG screenshot of the running Relay WebView2 (dev/QA tool, debug port 9333).

    python scripts/windows/cdp_shot.py out.png
"""

from __future__ import annotations

import base64
import json
import sys
import urllib.request

from websockets.sync.client import connect

targets = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json"))
page = next(t for t in targets if t.get("type") == "page")
with connect(page["webSocketDebuggerUrl"], max_size=2**26) as ws:
    ws.send(json.dumps({"id": 1, "method": "Page.captureScreenshot", "params": {"format": "png"}}))
    while True:
        message = json.loads(ws.recv())
        if message.get("id") == 1:
            with open(sys.argv[1], "wb") as handle:
                handle.write(base64.b64decode(message["result"]["data"]))
            break
print("saved", sys.argv[1])
