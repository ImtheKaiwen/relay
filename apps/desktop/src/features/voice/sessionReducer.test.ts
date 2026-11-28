import { describe, expect, it } from "vitest";
import type { RuntimeEvent } from "../../shared/api/contracts";
import { deriveOrbState, initialLiveState, liveReducer, type LiveState, MAX_TRANSCRIPT } from "./sessionReducer";

let sequence = 0;
function ev<T extends RuntimeEvent["type"]>(
  type: T,
  payload: Extract<RuntimeEvent, { type: T }>["payload"],
  sessionId: string | null = "ses-a",
): RuntimeEvent {
  sequence += 1;
  return {
    schema_version: "1.0",
    event_id: `e${sequence}`,
    session_id: sessionId,
    turn_id: 1,
    sequence,
    timestamp_utc: "2026-11-23T14:00:00Z",
    type,
    payload,
  } as RuntimeEvent;
}

const open: LiveState = { ...initialLiveState, connection: "open" };
const approval = {
  approval_id: "apr-1",
  call_id: "call-1",
  action: "tasks.add",
  target: { title: "Sunum" },
  params_hash: "a".repeat(64),
  expires_at: "2026-11-23T14:01:00Z",
  prompt_key: "approval.tasks_add",
  scope: "once" as const,
};

function run(state: LiveState, ...events: RuntimeEvent[]): LiveState {
  return events.reduce((s, event) => liveReducer(s, { type: "event", event }), state);
}

describe("liveReducer", () => {
  it("adopts the session id while starting and ignores other sessions", () => {
    let state = liveReducer(open, { type: "session_starting" });
    state = run(state, ev("session.state", { state: "ready", reason: null }));
    expect(state.sessionId).toBe("ses-a");
    state = run(state, ev("approval.requested", approval, "ses-OLD"));
    expect(state.approvals).toHaveLength(0);
  });

  it("removes approvals only when the runtime resolves them (no optimistic success)", () => {
    let state: LiveState = { ...open, sessionId: "ses-a", sessionState: "listening" };
    state = run(state, ev("approval.requested", approval));
    expect(state.approvals).toHaveLength(1);
    expect(state.tools[0]?.status).toBe("awaiting_approval");
    state = run(state, ev("approval.resolved", { approval_id: "apr-1", call_id: "call-1", decision: "deny", status: "expired" }));
    expect(state.approvals).toHaveLength(0);
    state = run(
      state,
      ev("tool.completed", {
        call_id: "call-1",
        tool_name: "tasks.add",
        outcome: "denied",
        error_code: "TOOL_DENIED",
        public_result: {},
      }),
    );
    expect(state.tools[0]).toMatchObject({ status: "denied", approvalStatus: "expired", errorCode: "TOOL_DENIED" });
  });

  it("records the runtime's pipeline stages per call and applies the pushed task snapshot", () => {
    let state: LiveState = { ...open, sessionId: "ses-a", sessionState: "listening" };
    for (const stage of ["received", "executed_succeeded", "tasks_snapshot_sent", "result_sent"] as const) {
      state = run(state, ev("tool.stage", { call_id: "call-1", tool_name: "tasks.add", stage }));
    }
    expect(state.tools).toHaveLength(1);
    expect(state.tools[0]?.stages).toEqual(["received", "executed_succeeded", "tasks_snapshot_sent", "result_sent"]);
    state = run(
      state,
      ev("tasks.snapshot", {
        tasks: [{ task_id: "t1", title: "Su içmek", notes: null, due_at: null, status: "open", created_at: "2026-11-25T10:00:00Z" }],
      }),
    );
    expect(state.tasks.map((t) => t.title)).toEqual(["Su içmek"]);
  });

  it("clears approvals when the session stops or the connection drops", () => {
    let state = run({ ...open, sessionId: "ses-a", sessionState: "listening" }, ev("approval.requested", approval));
    state = run(state, ev("session.state", { state: "stopped", reason: "user_stop" }));
    expect(state.approvals).toHaveLength(0);
    expect(state.sessionId).toBeNull();
    state = run({ ...open, sessionId: "ses-a", sessionState: "listening" }, ev("approval.requested", approval));
    state = liveReducer(state, { type: "connection", state: "disconnected" });
    expect(state.approvals).toHaveLength(0);
  });

  it("merges assistant deltas into one line and bounds the transcript", () => {
    let state: LiveState = { ...open, sessionId: "ses-a", sessionState: "speaking" };
    state = run(
      state,
      ev("transcript.delta", { speaker: "assistant", text_delta: "Mer", revision: 0 }),
      ev("transcript.delta", { speaker: "assistant", text_delta: "haba", revision: 1 }),
    );
    expect(state.transcript).toEqual([{ id: 1, speaker: "assistant", text: "Merhaba", final: false }]);
    state = run(state, ev("transcript.final", { speaker: "assistant", text: "Merhaba!" }));
    expect(state.transcript[0]).toMatchObject({ text: "Merhaba!", final: true });
    for (let i = 0; i < 150; i += 1) state = run(state, ev("transcript.final", { speaker: "user", text: `${i}` }));
    expect(state.transcript.length).toBe(MAX_TRANSCRIPT);
  });

  it("never shows emotion observations while emotion is off", () => {
    const observation = {
      session_id: "ses-1",
      emotion: "test_class_a",
      validity: "valid" as const,
      valid_for_ms: 8000,
      timestamp_ms: 1,
      energy: null,
      model_status: "ready" as const,
      model_score: null,
      source: "test_fake_adapter" as const,
      model_id: "m",
      model_version: "v",
      label: "test_class_a",
      uncertain: false,
      confidence: null,
      confidence_kind: "uncalibrated_model_score" as const,
      quality: "usable" as const,
      latency_ms: 1,
      capture_window: { start_monotonic_ms: 0, end_monotonic_ms: 1 },
    };
    const off = {
      mode: "off" as const,
      model_state: "off" as const,
      reason: null,
      source: null,
      model_id: null,
      model_version: null,
      adaptive_available: false,
      adaptive_blocked_reason: "PROVIDER_CONTEXT_UNSUPPORTED",
      queue_capacity: 2,
    };
    const state = run(open, ev("emotion.status", off, null), ev("emotion.observation", observation));
    expect(state.emotionObservation).toBeNull();
  });
});

describe("deriveOrbState", () => {
  it("distinguishes disconnected, permission, listening, processing, speaking and approval", () => {
    expect(deriveOrbState(initialLiveState, null)).toBe("disconnected");
    expect(deriveOrbState(open, "MIC_DENIED")).toBe("permission");
    expect(deriveOrbState({ ...open, sessionState: "listening" }, null)).toBe("listening");
    expect(deriveOrbState({ ...open, sessionState: "thinking" }, null)).toBe("processing");
    expect(deriveOrbState({ ...open, sessionState: "speaking" }, null)).toBe("speaking");
    expect(deriveOrbState({ ...open, sessionState: "listening", approvals: [approval] }, null)).toBe("approval");
    expect(deriveOrbState({ ...open, sessionState: "failed" }, null)).toBe("error");
  });
});

describe("transcript of a provider without sentence ends (GPT-Live)", () => {
  const delta = (speaker: "user" | "assistant", text: string) => ev("transcript.delta", { speaker, text_delta: text, revision: 1 });

  it("joins fragments, finishes a line when the other side starts and on stop", () => {
    let state: LiveState = { ...open, sessionId: "ses-a", sessionState: "listening" };
    state = run(state, delta("user", "Sürücü "), delta("user", "kapısını aç"), delta("assistant", "Sürücü kapısı "), delta("assistant", "açılıyor."));
    expect(state.transcript.map((l) => [l.speaker, l.text, l.final])).toEqual([
      ["user", "Sürücü kapısını aç", true],
      ["assistant", "Sürücü kapısı açılıyor.", false],
    ]);
    state = run(state, ev("session.state", { state: "stopped", reason: "user_stop" }));
    expect(state.transcript.every((l) => l.final)).toBe(true);
  });
});
