# @relay/contracts — schema source of truth

JSON Schema 2020-12 definitions for every Relay process boundary. Language
bindings are hand-written and **kept in lock-step by tests** against the shared
fixtures (no codegen yet; see ADR-004 in `documents/02_SYSTEM_ARCHITECTURE.md`).

| Schema | Boundary | Python | TypeScript | Rust |
|---|---|---|---|---|
| `schemas/v1/command.schema.json` | UI → runtime (loopback WS, text frames) | `relay_runtime.contracts.envelope` | `apps/desktop/src/shared/api/contracts.ts` | — |
| `schemas/v1/event.schema.json` | runtime → UI (loopback WS, text frames) | `relay_runtime.contracts.envelope` | `apps/desktop/src/shared/api/contracts.ts` | — |
| `schemas/v1/control.schema.json` | Rust host ↔ Python sidecar (`relay-control/1`, private stdio pipes) | `relay_runtime.ipc.control` | — | `src-tauri/src/sidecar/protocol.rs` |
| binary `relay-audio/1` | UI ↔ runtime audio frames | `relay_runtime.contracts.audio_frame` | `apps/desktop/src/shared/audio/frame.ts` | — |

`relay-audio/1` is a 16-byte little-endian header (`"RA"`, version 1, flags,
sequence u32, turn u32, monotonic ms u32) followed by PCM16LE mono 16 kHz.

## Fixture tests

- `fixtures/v1/<boundary>/valid|invalid/*.json` — every valid fixture must pass
  both the JSON Schema and the language model; every invalid one must fail both.
- Python: `services/relay-runtime/tests/test_contract_fixtures.py` (also validates
  every event produced by a real fake-provider session).
- TypeScript: `apps/desktop/src/shared/api/contracts.test.ts` (Ajv + decoder).
- Rust: `apps/desktop/src-tauri/src/sidecar/protocol.rs` tests (serde, control fixtures).

## Vehicle exchange

`vehicle.command` (event) and `vehicle.result` (command) carry their own `protocol: "vehicle/1"`;
see `documents/03_PROTOCOLS_AND_CONTRACTS.md`.

## Versioning

`schema_version` major.minor; unknown major ⇒ reject (fail closed). Emotion
events are part of 1.0 because no earlier client exists (deviation from the
"1.1" proposal in 03 §10.5, recorded in `CHANGES.md`).
