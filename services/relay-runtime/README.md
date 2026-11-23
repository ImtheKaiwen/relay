# relay-runtime

Relay's Python sidecar (composition root). It composes the pinned public
`kaiwen-gateway` (voice media bridge) and `kaiwen-agent` (tool policy,
approvals, idempotency) packages with Relay-owned product code: tasks tools,
the interactive approval gate, the provider/tool bridge, the emotion engine
foundation and the authenticated loopback WebSocket used by the desktop UI.

The sidecar is started by the Rust host. It is **not** a standalone server:

- stdin/stdout carry the private `relay-control/1` JSON-lines protocol
  (bootstrap token, health, credential handoff, shutdown). stdin EOF = parent
  died -> the runtime shuts down (orphan protection).
- The UI connects to `ws://127.0.0.1:<ephemeral>` and must authenticate with
  the per-run token in its first frame; Origin is allowlisted.
- Logs go to stderr and are redacted.

```powershell
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check . ; uv run pyright
```
