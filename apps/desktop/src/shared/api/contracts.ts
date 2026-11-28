/**
 * Relay UI <-> runtime contract v1.0 (TypeScript side).
 * Source of truth: packages/contracts/schemas/v1. `contracts.test.ts` checks this
 * decoder against the shared fixtures with Ajv so the two cannot drift silently.
 */

export const SCHEMA_VERSION = "1.0" as const;

export type Speaker = "user" | "assistant";
export type SessionStateName =
  | "connecting"
  | "ready"
  | "listening"
  | "speaking"
  | "thinking"
  | "reconnecting"
  | "stopping"
  | "stopped"
  | "failed";
export type EmotionModeName = "off" | "visual_only" | "adaptive";
export type EmotionModelState = "off" | "unavailable" | "loading" | "ready" | "degraded" | "error";

export interface ApprovalRequested {
  approval_id: string;
  call_id: string;
  action: string;
  target: Record<string, unknown>;
  params_hash: string;
  expires_at: string;
  prompt_key: string;
  scope: "once";
}

export interface ToolCompleted {
  call_id: string;
  tool_name: string;
  outcome: "succeeded" | "denied" | "failed";
  error_code: string | null;
  public_result: Record<string, unknown>;
}

export type ToolStageName =
  | "received"
  | "executed_succeeded"
  | "executed_denied"
  | "executed_failed"
  | "tasks_snapshot_sent"
  | "result_sent"
  | "result_not_delivered";

export interface ToolStage {
  call_id: string;
  tool_name: string;
  stage: ToolStageName;
}

export interface TaskItem {
  task_id: string;
  title: string;
  notes: string | null;
  due_at: string | null;
  status: "open" | "done";
  created_at: string;
}

export type PriceLabel =
  | "audio_input_per_1m_tokens"
  | "audio_cached_input_per_1m_tokens"
  | "audio_output_per_1m_tokens"
  | "text_input_per_1m_tokens"
  | "text_output_per_1m_tokens"
  | "active_session_per_minute"
  | "backend_input_per_1m_tokens"
  | "backend_cached_input_per_1m_tokens"
  | "backend_output_per_1m_tokens";

/** Source-dated official price record (never guessed; see runtime providers/pricing.py). */
export interface ModelPricing {
  model_id: string;
  currency: "USD";
  billing: "per_token" | "per_duration";
  items: { label: PriceLabel; usd: number }[];
  estimate_usd_per_minute: number | null;
  source_url: string;
  retrieved_on: string;
  notes: string[];
}

export interface LiveLimits {
  notice_version: string;
  default_max_duration_s: number;
  min_max_duration_s: number;
  max_duration_s: number;
  warn_threshold_usd: number;
  max_live_sessions_per_run: number;
  remaining_live_sessions: number;
}

export interface LiveConsent {
  notice_version: string;
  max_duration_s: number;
}

export interface CatalogProvider {
  provider_id: string;
  display_name: string;
  transport?: string;
  models: string[];
  capabilities: Record<string, unknown>;
  verification: "test_only" | "verified_live" | "not_verified" | "blocked";
  requires_api_key: boolean;
  blocked_reason: string | null;
  pricing: ModelPricing[] | null;
  selectable: boolean;
  unavailable_reason: string | null;
  live_limits?: LiveLimits | null;
}

export interface EmotionStatus {
  mode: EmotionModeName;
  model_state: EmotionModelState;
  reason: string | null;
  source: "local_emotion_model" | "test_fake_adapter" | null;
  model_id: string | null;
  model_version: string | null;
  adaptive_available: boolean;
  adaptive_blocked_reason: string | null;
  queue_capacity: number | null;
}

export type EmotionValidity = "valid" | "no_speech" | "not_speech" | "low_confidence" | "error";
export type EmotionTone = "neutral" | "supportive" | "calm" | "energetic";

export interface EmotionGuidance {
  state: "applied" | "cleared" | "rejected";
  tone: EmotionTone;
}

export interface EmotionObservation {
  session_id: string;
  /** The estimated class, or "neutral" when `validity` says there is no usable estimate. */
  emotion: string;
  validity: EmotionValidity;
  valid_for_ms: number;
  timestamp_ms: number;
  energy: number | null;
  model_status: EmotionModelState;
  /** The model's own score; never shown as a percentage unless calibrated. */
  model_score: number | null;
  source: "local_emotion_model" | "test_fake_adapter";
  model_id: string;
  model_version: string;
  label: string | null;
  uncertain: boolean;
  confidence: number | null;
  confidence_kind: "uncalibrated_model_score" | "calibrated_probability";
  quality: "usable" | "low_signal" | "silence" | "out_of_domain" | "error";
  latency_ms: number;
  capture_window: { start_monotonic_ms: number; end_monotonic_ms: number };
}

/** The assistant asks the on-screen vehicle simulation to do (or report) something. */
export interface VehicleCommandEvent {
  protocol: "vehicle/1";
  vehicle_request_id: string;
  commands: Record<string, unknown>[];
}

export interface VehicleResultCommand {
  protocol: "vehicle/1";
  session_id: string;
  vehicle_request_id: string;
  results: object[];
  state: object;
}

export interface EventPayloads {
  "vehicle.command": VehicleCommandEvent;
  "auth.ok": { connection_id: string; protocol_version: "1.0" };
  "command.result": {
    request_id: string | null;
    ok: boolean;
    error_code: string | null;
    data?: Record<string, unknown>;
  };
  "session.state": {
    state: SessionStateName;
    reason: string | null;
    capabilities?: Record<string, unknown>;
  };
  "transcript.delta": { speaker: Speaker; text_delta: string; revision: number };
  "transcript.final": { speaker: Speaker; text: string };
  "tool.proposed": {
    call_id: string;
    tool_name: string;
    summary_key: string;
    target: Record<string, unknown>;
  };
  "approval.requested": ApprovalRequested;
  "approval.resolved": {
    approval_id: string;
    call_id: string;
    decision: "approve" | "deny";
    status: "approved" | "denied" | "expired" | "cancelled";
  };
  "tool.completed": ToolCompleted;
  "tool.stage": ToolStage;
  "runtime.health": {
    component: string;
    status: "healthy" | "degraded" | "unavailable";
    code: string | null;
  };
  "error.public": { code: string; recoverable: boolean; message_key: string };
  "emotion.status": EmotionStatus;
  "emotion.observation": EmotionObservation;
  "emotion.guidance": EmotionGuidance;
  "tasks.snapshot": { tasks: TaskItem[] };
  "catalog.snapshot": {
    providers: CatalogProvider[];
    pricing_catalog: null;
    api_key_configured: boolean;
  };
}

export type EventType = keyof EventPayloads;

export type RuntimeEvent = {
  [K in EventType]: {
    schema_version: "1.0";
    event_id: string;
    session_id: string | null;
    turn_id: number | null;
    sequence: number;
    timestamp_utc: string;
    type: K;
    payload: EventPayloads[K];
  };
}[EventType];

export interface CommandPayloads {
  auth: { token: string };
  "session.start": { provider_id: string; model_id: string; live_consent?: LiveConsent };
  "session.stop": Record<string, never>;
  "session.interrupt": Record<string, never>;
  "session.input_text": { text: string };
  "approval.respond": { approval_id: string; decision: "approve" | "deny"; params_hash: string };
  "emotion.set_mode": {
    mode: EmotionModeName;
    consent_version: string;
    local_analysis_consent: boolean;
    share_with_provider_consent: boolean;
  };
  "tasks.list": Record<string, never>;
  "catalog.get": Record<string, never>;
  "runtime.ping": Record<string, never>;
  "vehicle.result": VehicleResultCommand;
}

export type CommandType = keyof CommandPayloads;

export interface CommandEnvelope<K extends CommandType = CommandType> {
  schema_version: "1.0";
  request_id: string;
  type: K;
  payload: CommandPayloads[K];
}

const EVENT_TYPES: ReadonlySet<string> = new Set<EventType>([
  "auth.ok",
  "command.result",
  "session.state",
  "transcript.delta",
  "transcript.final",
  "tool.proposed",
  "approval.requested",
  "approval.resolved",
  "tool.completed",
  "tool.stage",
  "runtime.health",
  "error.public",
  "emotion.status",
  "emotion.observation",
  "emotion.guidance",
  "tasks.snapshot",
  "catalog.snapshot",
  "vehicle.command",
]);

const ENVELOPE_KEYS = new Set([
  "schema_version",
  "event_id",
  "session_id",
  "turn_id",
  "sequence",
  "timestamp_utc",
  "type",
  "payload",
]);

export class ContractError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ContractError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const isStr = (v: unknown): v is string => typeof v === "string";
const isNullableStr = (v: unknown): boolean => v === null || typeof v === "string";
const isBool = (v: unknown): v is boolean => typeof v === "boolean";
const isInt = (v: unknown): v is number => Number.isInteger(v);
const oneOf = (v: unknown, values: readonly unknown[]): boolean => values.includes(v);

type Check = (payload: Record<string, unknown>) => boolean;

/** Minimal structural checks for safety-relevant payloads (unknown keys rejected). */
const PAYLOAD_CHECKS: Partial<Record<EventType, { keys: readonly string[]; check: Check }>> = {
  "approval.requested": {
    keys: ["approval_id", "call_id", "action", "target", "params_hash", "expires_at", "prompt_key", "scope"],
    check: (p) =>
      isStr(p.approval_id) &&
      isStr(p.call_id) &&
      isStr(p.action) &&
      isRecord(p.target) &&
      isStr(p.params_hash) &&
      /^[0-9a-f]{64}$/.test(p.params_hash) &&
      isStr(p.expires_at) &&
      isStr(p.prompt_key) &&
      p.scope === "once",
  },
  "vehicle.command": {
    keys: ["protocol", "vehicle_request_id", "commands"],
    check: (p) =>
      p.protocol === "vehicle/1" &&
      isStr(p.vehicle_request_id) &&
      /^veh-[0-9a-f]{16}$/.test(p.vehicle_request_id) &&
      Array.isArray(p.commands) &&
      p.commands.length <= 8 &&
      p.commands.every(
        (command) => isRecord(command) && oneOf(command.type, ["set_opening", "set_light", "set_view", "reset"]),
      ),
  },
  "approval.resolved": {
    keys: ["approval_id", "call_id", "decision", "status"],
    check: (p) =>
      isStr(p.approval_id) &&
      isStr(p.call_id) &&
      oneOf(p.decision, ["approve", "deny"]) &&
      oneOf(p.status, ["approved", "denied", "expired", "cancelled"]),
  },
  "tool.completed": {
    keys: ["call_id", "tool_name", "outcome", "error_code", "public_result"],
    check: (p) =>
      isStr(p.call_id) &&
      isStr(p.tool_name) &&
      oneOf(p.outcome, ["succeeded", "denied", "failed"]) &&
      isNullableStr(p.error_code) &&
      isRecord(p.public_result),
  },
  "tool.stage": {
    keys: ["call_id", "tool_name", "stage"],
    check: (p) =>
      isStr(p.call_id) &&
      isStr(p.tool_name) &&
      oneOf(p.stage, [
        "received",
        "executed_succeeded",
        "executed_denied",
        "executed_failed",
        "tasks_snapshot_sent",
        "result_sent",
        "result_not_delivered",
      ]),
  },
  "session.state": {
    keys: ["state", "reason", "capabilities"],
    check: (p) =>
      oneOf(p.state, [
        "connecting",
        "ready",
        "listening",
        "speaking",
        "thinking",
        "reconnecting",
        "stopping",
        "stopped",
        "failed",
      ]) && isNullableStr(p.reason),
  },
  "error.public": {
    keys: ["code", "recoverable", "message_key"],
    check: (p) => isStr(p.code) && /^[A-Z][A-Z_]{2,48}$/.test(p.code) && isBool(p.recoverable) && isStr(p.message_key),
  },
  "emotion.guidance": {
    keys: ["state", "tone"],
    check: (p) =>
      oneOf(p.state, ["applied", "cleared", "rejected"]) &&
      oneOf(p.tone, ["neutral", "supportive", "calm", "energetic"]),
  },
  "emotion.observation": {
    keys: [
      "session_id",
      "emotion",
      "validity",
      "valid_for_ms",
      "timestamp_ms",
      "energy",
      "model_status",
      "model_score",
      "source",
      "model_id",
      "model_version",
      "label",
      "uncertain",
      "confidence",
      "confidence_kind",
      "quality",
      "latency_ms",
      "capture_window",
    ],
    check: (p) =>
      isStr(p.session_id) &&
      isStr(p.emotion) &&
      /^[a-z][a-z0-9_]{0,31}$/.test(p.emotion) &&
      oneOf(p.validity, ["valid", "no_speech", "not_speech", "low_confidence", "error"]) &&
      isInt(p.valid_for_ms) &&
      oneOf(p.source, ["local_emotion_model", "test_fake_adapter"]) &&
      (p.label === null || (isStr(p.label) && /^[a-z][a-z0-9_]{0,31}$/.test(p.label))) &&
      isBool(p.uncertain) &&
      (p.confidence === null ||
        (typeof p.confidence === "number" && p.confidence >= 0 && p.confidence <= 1)) &&
      oneOf(p.quality, ["usable", "low_signal", "silence", "out_of_domain", "error"]),
  },
  "transcript.final": {
    keys: ["speaker", "text"],
    check: (p) => oneOf(p.speaker, ["user", "assistant"]) && isStr(p.text) && p.text.length <= 2000,
  },
  "transcript.delta": {
    keys: ["speaker", "text_delta", "revision"],
    check: (p) =>
      oneOf(p.speaker, ["user", "assistant"]) &&
      isStr(p.text_delta) &&
      p.text_delta.length <= 2000 &&
      isInt(p.revision),
  },
  "catalog.snapshot": {
    keys: ["providers", "pricing_catalog", "api_key_configured"],
    check: (p) =>
      Array.isArray(p.providers) &&
      p.providers.every(isCatalogProviderShape) &&
      p.pricing_catalog === null &&
      isBool(p.api_key_configured),
  },
};

const PRICE_SOURCE = /^https:\/\/(developers|platform)[.]openai[.]com\//;

function isPricingShape(value: unknown): boolean {
  if (typeof value !== "object" || value === null) return false;
  const p = value as Record<string, unknown>;
  return (
    p.currency === "USD" &&
    oneOf(p.billing, ["per_token", "per_duration"]) &&
    Array.isArray(p.items) &&
    p.items.every(
      (item) =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as Record<string, unknown>).usd === "number" &&
        ((item as Record<string, unknown>).usd as number) >= 0,
    ) &&
    (p.estimate_usd_per_minute === null ||
      (typeof p.estimate_usd_per_minute === "number" && p.estimate_usd_per_minute >= 0)) &&
    isStr(p.source_url) &&
    PRICE_SOURCE.test(p.source_url) &&
    isStr(p.retrieved_on) &&
    /^\d{4}-\d{2}-\d{2}$/.test(p.retrieved_on)
  );
}

/** Prices are only rendered when they carry an official source and a retrieval date. */
function isCatalogProviderShape(value: unknown): boolean {
  if (typeof value !== "object" || value === null) return false;
  const p = value as Record<string, unknown>;
  return (
    isStr(p.provider_id) &&
    Array.isArray(p.models) &&
    isBool(p.selectable) &&
    (p.pricing === null || (Array.isArray(p.pricing) && p.pricing.every(isPricingShape)))
  );
}

/** Strictly decode one runtime text frame. Throws ContractError on any violation. */
export function decodeEvent(raw: string): RuntimeEvent {
  if (raw.length > 256 * 1024) throw new ContractError("frame too large");
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    throw new ContractError("invalid json");
  }
  if (!isRecord(data)) throw new ContractError("event must be an object");
  for (const key of Object.keys(data)) {
    if (!ENVELOPE_KEYS.has(key)) throw new ContractError(`unexpected envelope key ${key}`);
  }
  if (data.schema_version !== SCHEMA_VERSION) throw new ContractError("unsupported schema_version");
  if (!isStr(data.type) || !EVENT_TYPES.has(data.type)) throw new ContractError("unknown event type");
  if (!isStr(data.event_id) || !isStr(data.timestamp_utc)) throw new ContractError("bad envelope");
  if (!isInt(data.sequence) || data.sequence < 0) throw new ContractError("bad sequence");
  if (!isNullableStr(data.session_id)) throw new ContractError("bad session_id");
  if (!(data.turn_id === null || (isInt(data.turn_id) && data.turn_id >= 0))) {
    throw new ContractError("bad turn_id");
  }
  if (!isRecord(data.payload)) throw new ContractError("payload must be an object");
  const rule = PAYLOAD_CHECKS[data.type as EventType];
  if (rule) {
    for (const key of Object.keys(data.payload)) {
      if (!rule.keys.includes(key)) throw new ContractError(`unexpected payload key ${key}`);
    }
    if (!rule.check(data.payload)) throw new ContractError(`invalid ${data.type} payload`);
  }
  return data as unknown as RuntimeEvent;
}

export function encodeCommand<K extends CommandType>(
  type: K,
  payload: CommandPayloads[K],
  requestId: string,
): string {
  const envelope: CommandEnvelope<K> = {
    schema_version: SCHEMA_VERSION,
    request_id: requestId,
    type,
    payload,
  };
  return JSON.stringify(envelope);
}
