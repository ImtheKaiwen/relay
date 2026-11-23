import { readFileSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import Ajv2020 from "ajv/dist/2020.js";
import { describe, expect, it } from "vitest";
import { ContractError, decodeEvent, encodeCommand } from "./contracts";

const CONTRACTS = resolve(__dirname, "../../../../../packages/contracts");

function loadSchema(name: string): object {
  return JSON.parse(readFileSync(join(CONTRACTS, "schemas/v1", `${name}.schema.json`), "utf8")) as object;
}

function fixtures(kind: string, validity: "valid" | "invalid"): [string, string][] {
  const dir = join(CONTRACTS, "fixtures/v1", kind, validity);
  return readdirSync(dir)
    .filter((f) => f.endsWith(".json"))
    .map((f) => [f, readFileSync(join(dir, f), "utf8")]);
}

const ajv = new Ajv2020({ strict: false, allErrors: true });
const validateEvent = ajv.compile(loadSchema("event"));
const validateCommand = ajv.compile(loadSchema("command"));

describe("event fixtures (schema + TS decoder agree)", () => {
  it.each(fixtures("events", "valid"))("accepts %s", (_name, raw) => {
    expect(validateEvent(JSON.parse(raw))).toBe(true);
    expect(() => decodeEvent(raw)).not.toThrow();
  });

  it.each(fixtures("events", "invalid"))("schema rejects %s", (_name, raw) => {
    expect(validateEvent(JSON.parse(raw))).toBe(false);
  });

  // The decoder enforces strict checks on safety-relevant payloads; these invalid
  // fixtures must be rejected by the TS decoder as well.
  const decoderMustReject = [
    "unknown_type.json",
    "negative_sequence.json",
    "observation_score_out_of_range.json",
    "observation_free_text_label.json",
    "approval_scope_always.json",
    "catalog_with_price.json",
    "session_state_unknown.json",
    "error_with_trace.json",
  ];
  it.each(fixtures("events", "invalid").filter(([n]) => decoderMustReject.includes(n)))(
    "decoder rejects %s",
    (_name, raw) => {
      expect(() => decodeEvent(raw)).toThrow(ContractError);
    },
  );
});

describe("command encoding matches schema", () => {
  it("encodes every valid command fixture identically", () => {
    for (const [, raw] of fixtures("commands", "valid")) {
      const parsed = JSON.parse(raw) as { type: never; payload: never; request_id: string };
      const encoded = encodeCommand(parsed.type, parsed.payload, parsed.request_id);
      expect(validateCommand(JSON.parse(encoded))).toBe(true);
    }
  });

  it.each(fixtures("commands", "invalid"))("schema rejects %s", (_name, raw) => {
    expect(validateCommand(JSON.parse(raw))).toBe(false);
  });
});

describe("decoder hardening", () => {
  it("rejects unknown schema versions and oversize frames", () => {
    const base = JSON.parse(fixtures("events", "valid")[0]?.[1] ?? "{}") as Record<string, unknown>;
    expect(() => decodeEvent(JSON.stringify({ ...base, schema_version: "2.0" }))).toThrow(ContractError);
    expect(() => decodeEvent("x".repeat(300 * 1024))).toThrow(ContractError);
    expect(() => decodeEvent("not json")).toThrow(ContractError);
  });
});
