/**
 * Pure reducer for the live screen. Authoritative state lives in the runtime;
 * this is a transient projection (02 §5 "State sınırları"). Events from another
 * session are ignored, approvals disappear only on `approval.resolved` (no
 * optimistic success, 05 S5), and all lists are bounded.
 */
import type {
  ApprovalRequested,
  CatalogProvider,
  EmotionGuidance,
  EmotionObservation,
  EmotionStatus,
  RuntimeEvent,
  SessionStateName,
  Speaker,
  TaskItem,
} from "../../shared/api/contracts";

export type ConnectionState = "disconnected" | "connecting" | "open" | "auth_failed" | "unavailable";
export type LocalSessionState = SessionStateName | "idle" | "starting";

export interface TranscriptLine {
  id: number;
  speaker: Speaker;
  text: string;
  final: boolean;
}

export type ToolStatus = "proposed" | "awaiting_approval" | "succeeded" | "denied" | "failed";

export interface ToolActivity {
  callId: string;
  toolName: string;
  status: ToolStatus;
  target: Record<string, unknown>;
  errorCode: string | null;
  approvalStatus: string | null;
  /** Privacy-safe pipeline stages the runtime reported for this call, in order. */
  stages: string[];
}

export interface LiveState {
  connection: ConnectionState;
  sessionId: string | null;
  sessionState: LocalSessionState;
  capabilities: Record<string, unknown> | null;
  transcript: TranscriptLine[];
  tools: ToolActivity[];
  approvals: ApprovalRequested[];
  tasks: TaskItem[];
  emotionStatus: EmotionStatus | null;
  emotionObservation: EmotionObservation | null;
  emotionGuidance: EmotionGuidance | null;
  catalog: CatalogProvider[];
  lastStopReason: string | null;
  /** Why the session is in its current state (e.g. the provider heard speech). */
  stateReason: string | null;
  apiKeyConfigured: boolean;
  lastError: { code: string; recoverable: boolean } | null;
  nextLineId: number;
}

export const MAX_TRANSCRIPT = 100;
export const MAX_TOOLS = 20;

export const initialLiveState: LiveState = {
  connection: "disconnected",
  sessionId: null,
  sessionState: "idle",
  capabilities: null,
  transcript: [],
  tools: [],
  approvals: [],
  tasks: [],
  emotionStatus: null,
  emotionObservation: null,
  emotionGuidance: null,
  catalog: [],
  lastStopReason: null,
  stateReason: null,
  apiKeyConfigured: false,
  lastError: null,
  nextLineId: 1,
};

export type LiveAction =
  | { type: "connection"; state: ConnectionState }
  | { type: "session_starting" }
  | { type: "session_start_failed"; code: string }
  | { type: "session_started"; sessionId: string }
  | { type: "event"; event: RuntimeEvent }
  | { type: "local_error"; code: string; recoverable: boolean }
  | { type: "clear_error" };

function upsertTool(tools: ToolActivity[], callId: string, patch: Partial<ToolActivity>): ToolActivity[] {
  const index = tools.findIndex((t) => t.callId === callId);
  if (index === -1) {
    const created: ToolActivity = {
      callId,
      toolName: patch.toolName ?? "unknown",
      status: patch.status ?? "proposed",
      target: patch.target ?? {},
      errorCode: patch.errorCode ?? null,
      approvalStatus: patch.approvalStatus ?? null,
      stages: patch.stages ?? [],
    };
    return [...tools, created].slice(-MAX_TOOLS);
  }
  const next = tools.slice();
  const current = next[index];
  if (current) next[index] = { ...current, ...patch };
  return next;
}

function addTranscript(state: LiveState, speaker: Speaker, text: string, final: boolean): LiveState {
  const lines = state.transcript.slice();
  const lastIndex = lines.length - 1;
  const last = lines[lastIndex];
  if (last && last.speaker === speaker && !last.final) {
    lines[lastIndex] = { ...last, text: final ? text : last.text + text, final };
    return { ...state, transcript: lines };
  }
  // GPT-Live sends no "final" for a sentence: it is finished when someone else's line begins.
  if (last && !last.final) lines[lastIndex] = { ...last, final: true };
  lines.push({ id: state.nextLineId, speaker, text, final });
  return { ...state, transcript: lines.slice(-MAX_TRANSCRIPT), nextLineId: state.nextLineId + 1 };
}

function belongsToSession(state: LiveState, event: RuntimeEvent): boolean {
  if (event.session_id === null) return true;
  if (state.sessionId === null) return state.sessionState === "starting";
  return event.session_id === state.sessionId;
}

function reduceEvent(state: LiveState, event: RuntimeEvent): LiveState {
  if (!belongsToSession(state, event)) return state; // stale session: ignore
  const adopted =
    state.sessionId === null && event.session_id !== null ? { ...state, sessionId: event.session_id } : state;
  switch (event.type) {
    case "session.state": {
      const { state: name, capabilities } = event.payload;
      const next: LiveState = { ...adopted, sessionState: name, stateReason: event.payload.reason };
      if (capabilities) next.capabilities = capabilities;
      if (name === "stopped" || name === "failed") {
        return {
          ...next,
          sessionId: null,
          approvals: [],
          capabilities: null,
          transcript: next.transcript.map((line) => (line.final ? line : { ...line, final: true })),
          lastStopReason: event.payload.reason ?? null,
          emotionObservation: null,
          emotionGuidance: null,
        };
      }
      return next;
    }
    case "transcript.delta":
      return addTranscript(adopted, event.payload.speaker, event.payload.text_delta, false);
    case "transcript.final":
      return addTranscript(adopted, event.payload.speaker, event.payload.text, true);
    case "tool.proposed":
      return {
        ...adopted,
        tools: upsertTool(adopted.tools, event.payload.call_id, {
          toolName: event.payload.tool_name,
          status: "proposed",
          target: event.payload.target,
        }),
      };
    case "approval.requested":
      return {
        ...adopted,
        approvals: [...adopted.approvals.filter((a) => a.approval_id !== event.payload.approval_id), event.payload],
        tools: upsertTool(adopted.tools, event.payload.call_id, {
          toolName: event.payload.action,
          status: "awaiting_approval",
          target: event.payload.target,
        }),
      };
    case "approval.resolved":
      return {
        ...adopted,
        approvals: adopted.approvals.filter((a) => a.approval_id !== event.payload.approval_id),
        tools: upsertTool(adopted.tools, event.payload.call_id, { approvalStatus: event.payload.status }),
      };
    case "tool.completed":
      return {
        ...adopted,
        tools: upsertTool(adopted.tools, event.payload.call_id, {
          toolName: event.payload.tool_name,
          status: event.payload.outcome,
          errorCode: event.payload.error_code,
        }),
      };
    case "tool.stage": {
      const known = adopted.tools.find((t) => t.callId === event.payload.call_id);
      const stages = [...(known?.stages ?? []), event.payload.stage].slice(-12);
      return {
        ...adopted,
        tools: upsertTool(adopted.tools, event.payload.call_id, {
          toolName: event.payload.tool_name,
          stages,
        }),
      };
    }
    case "tasks.snapshot":
      return { ...adopted, tasks: event.payload.tasks.slice(0, 50) };
    case "catalog.snapshot":
      return { ...adopted, catalog: event.payload.providers, apiKeyConfigured: event.payload.api_key_configured };
    case "emotion.status":
      return {
        ...adopted,
        emotionStatus: event.payload,
        emotionObservation: event.payload.mode === "off" ? null : adopted.emotionObservation,
        emotionGuidance: event.payload.mode === "adaptive" ? adopted.emotionGuidance : null,
      };
    case "emotion.guidance":
      return { ...adopted, emotionGuidance: event.payload };
    case "emotion.observation":
      if (adopted.emotionStatus?.mode === "off") return adopted; // never show results while off
      return { ...adopted, emotionObservation: event.payload };
    case "error.public":
      return { ...adopted, lastError: { code: event.payload.code, recoverable: event.payload.recoverable } };
    case "runtime.health":
    case "auth.ok":
    case "command.result":
    case "vehicle.command": // answered by useVehicleCommands, nothing to show
      return adopted;
  }
}

export function liveReducer(state: LiveState, action: LiveAction): LiveState {
  switch (action.type) {
    case "connection":
      if (action.state !== "open") {
        return { ...state, connection: action.state, sessionId: null, sessionState: "idle", approvals: [] };
      }
      return { ...state, connection: action.state };
    case "session_starting":
      return {
        ...state,
        sessionState: "starting",
        sessionId: null,
        transcript: [],
        tools: [],
        lastError: null,
        lastStopReason: null,
      };
    case "session_start_failed":
      return { ...state, sessionState: "idle", sessionId: null, lastError: { code: action.code, recoverable: true } };
    case "session_started":
      return { ...state, sessionId: action.sessionId };
    case "event":
      return reduceEvent(state, action.event);
    case "local_error":
      return { ...state, lastError: { code: action.code, recoverable: action.recoverable } };
    case "clear_error":
      return { ...state, lastError: null };
  }
}

export type OrbState =
  | "disconnected"
  | "permission"
  | "idle"
  | "listening"
  | "processing"
  | "speaking"
  | "approval"
  | "error";

export function deriveOrbState(state: LiveState, micError: string | null): OrbState {
  if (state.connection !== "open") return "disconnected";
  if (micError === "MIC_DENIED") return "permission";
  if (state.sessionState === "failed" || (state.lastError && !state.lastError.recoverable)) return "error";
  if (state.approvals.length > 0) return "approval";
  switch (state.sessionState) {
    case "listening":
    case "ready":
      return "listening";
    case "speaking":
      return "speaking";
    case "thinking":
    case "connecting":
    case "starting":
    case "reconnecting":
    case "stopping":
      return "processing";
    case "idle":
    case "stopped":
      return "idle";
  }
  return "idle";
}
