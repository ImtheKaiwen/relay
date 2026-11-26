import { type SyntheticEvent, useEffect, useRef, useState } from "react";
import type { RuntimeController } from "../../app/useRuntime";
import type { ApprovalRequested, LiveConsent } from "../../shared/api/contracts";
import {
  CaptureError,
  type CaptureClock,
  createCaptureClock,
  type LevelRef,
  type MicrophoneCapture,
  startMicrophoneCapture,
} from "../../shared/audio/capture";

import { AudioPlayback } from "../../shared/audio/playback";
import { loadAudioPrefs } from "../../shared/state/preferences";
import { errorText, tr } from "../../shared/i18n/tr";
import { ApprovalCard, type ApprovalDecision } from "../approvals/ApprovalCard";
import { EmotionIndicator } from "../emotion/EmotionIndicator";
import { LevelMeter } from "../audio/LevelMeter";
import { LiveTestConsent } from "../live/LiveTestConsent";
import { TasksPanel } from "../tasks/TasksPanel";
import { deriveOrbState } from "./sessionReducer";
import { VoiceOrb } from "./VoiceOrb";

interface Props {
  runtime: RuntimeController;
  model: { providerId: string; modelId: string } | null;
  onOpenSettings?: () => void;
}

/** S4 — live screen: orb, transcript, tool activity, approvals, tasks, emotion. */
export function LiveSession({ runtime, model, onOpenSettings }: Props) {
  const { state, dispatch, getClient, setAudioHandler } = runtime;
  const micLevel = useRef<number>(0) as LevelRef;
  const outputLevel = useRef<number>(0) as LevelRef;
  const playbackRef = useRef<AudioPlayback | null>(null);
  const captureRef = useRef<MicrophoneCapture | null>(null);
  const clockRef = useRef<CaptureClock>(createCaptureClock());
  const [micStatus, setMicStatus] = useState<string | null>(null);
  const [micStarting, setMicStarting] = useState(false);
  const [micOn, setMicOn] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const textRef = useRef<HTMLInputElement>(null);

  const sessionActive = state.sessionId !== null && !["stopped", "failed", "idle"].includes(state.sessionState);
  const isFake = model?.providerId === "fake-scripted";
  const catalogEntry = state.catalog.find((p) => p.provider_id === model?.providerId);
  const isLive = Boolean(catalogEntry?.live_limits);
  const textInput = state.capabilities?.text_input === true;

  // Assistant audio -> bounded playback (outside React state).
  useEffect(() => {
    const playback = new AudioPlayback(outputLevel);
    playbackRef.current = playback;
    void playback.setOutputDevice(loadAudioPrefs().speakerDeviceId);
    setAudioHandler((frame) => {
      playback.enqueue(frame);
    });
    return () => {
      setAudioHandler(null);
      playbackRef.current = null;
      void playback.close();
    };
  }, [setAudioHandler, outputLevel]);

  // Release the microphone whenever the session ends (PRD-011).
  useEffect(() => {
    if (!sessionActive && captureRef.current) {
      const capture = captureRef.current;
      captureRef.current = null;
      void capture.stop();
      setMicOn(false);
    }
  }, [sessionActive]);

  useEffect(
    () => () => {
      const capture = captureRef.current;
      captureRef.current = null;
      void capture?.stop();
    },
    [],
  );

  // Refresh the task list after a successful task tool call.
  const lastTool = state.tools.at(-1);
  useEffect(() => {
    if (lastTool?.status === "succeeded" && lastTool.toolName === "tasks.add") {
      void getClient()?.request("tasks.list", {}).catch(() => undefined);
    }
  }, [lastTool?.status, lastTool?.toolName, lastTool?.callId, getClient]);

  const start = async (liveConsent?: LiveConsent) => {
    const client = getClient();
    if (!client || !model) return;
    if (isLive && !liveConsent) return; // paid sessions only start from the consent card
    setBusy(true);
    dispatch({ type: "session_starting" });
    try {
      const result = await client.request("session.start", {
        provider_id: model.providerId,
        model_id: model.modelId,
        ...(liveConsent ? { live_consent: liveConsent } : {}),
      });
      if (!result.ok) {
        dispatch({ type: "session_start_failed", code: result.error_code ?? "PROVIDER_UNAVAILABLE" });
      } else if (typeof result.data?.session_id === "string") {
        dispatch({ type: "session_started", sessionId: result.data.session_id });
      }
    } catch {
      dispatch({ type: "session_start_failed", code: "RUNTIME_UNAVAILABLE" });
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    setBusy(true);
    playbackRef.current?.flush();
    try {
      await getClient()?.request("session.stop", {});
    } catch {
      /* the runtime also stops the session when the socket closes */
    } finally {
      setBusy(false);
    }
  };

  const toggleMic = async () => {
    if (captureRef.current) {
      const capture = captureRef.current;
      captureRef.current = null;
      await capture.stop();
      setMicOn(false);
      return;
    }
    setMicError(null);
    setMicStarting(true);
    try {
      const prefs = loadAudioPrefs();
      const capture = await startMicrophoneCapture(
        (frame) => getClient()?.sendAudio(frame) ?? false,
        micLevel,
        {
          deviceId: prefs.micDeviceId,
          rawAudio: prefs.rawAudio,
          clock: clockRef.current,
          onEnded: (code) => {
            // Device unplugged or revoked mid-session: release it and tell the user.
            const ended = captureRef.current;
            captureRef.current = null;
            void ended?.stop();
            setMicOn(false);
            setMicError(code);
          },
        },
      );
      captureRef.current = capture;
      setMicOn(true);
    } catch (error) {
      setMicError(error instanceof CaptureError ? error.code : "MIC_UNAVAILABLE");
    } finally {
      setMicStarting(false);
    }
  };

  // Coarse (1 Hz) microphone health line: proves frames really flow, outside React per-frame state.
  useEffect(() => {
    if (!micOn) return;
    const timer = window.setInterval(() => {
      const stats = captureRef.current?.stats();
      if (!stats) return;
      const signal = stats.silentMs < 3000 && stats.signalSeen ? tr.audio.liveSignal : tr.audio.liveSilent;
      setMicStatus(`${signal} · ${String(stats.dropped)} ${tr.audio.liveDropped}`);
    }, 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, [micOn]);

  const interrupt = async () => {
    playbackRef.current?.flush();
    await getClient()
      ?.request("session.interrupt", {})
      .catch(() => undefined);
  };

  const sendText = async (event: SyntheticEvent) => {
    event.preventDefault();
    const input = textRef.current;
    const text = input?.value.trim();
    if (!input || !text) return;
    input.value = "";
    const result = await getClient()
      ?.request("session.input_text", { text: text.slice(0, 500) })
      .catch(() => null);
    if (result && !result.ok) dispatch({ type: "local_error", code: result.error_code ?? "default", recoverable: true });
  };

  const decide = async (approval: ApprovalRequested, decision: ApprovalDecision): Promise<string | null> => {
    const client = getClient();
    if (!client) return "RUNTIME_UNAVAILABLE";
    try {
      const result = await client.request("approval.respond", {
        approval_id: approval.approval_id,
        decision,
        params_hash: approval.params_hash,
      });
      return result.ok ? null : (result.error_code ?? "default");
    } catch {
      return "RUNTIME_UNAVAILABLE";
    }
  };

  const orbState = deriveOrbState(state, micError);

  return (
    <div className="app-shell">
      <div className="page">
        {isFake && (
          <p className="badge badge-warning" style={{ marginBottom: "1rem" }}>
            {tr.live.fakeBadge}
          </p>
        )}
        <div className="live-grid">
          <div className="stack">
            <VoiceOrb state={orbState} micLevel={micLevel} outputLevel={outputLevel} />
            {state.lastStopReason === "live_limit_reached" && (
              <p className="badge badge-warning" role="status">
                {tr.liveTest.limitReached}
              </p>
            )}
            {isLive && !sessionActive && catalogEntry && model && (
              <LiveTestConsent
                provider={catalogEntry}
                modelId={model.modelId}
                disabled={busy || state.connection !== "open"}
                onStart={(consent) => void start(consent)}
              />
            )}
            {micStarting && (
              <p className="caption" role="status">
                {tr.audio.micStarting}
              </p>
            )}
            {micOn && (
              <div className="row">
                <LevelMeter level={micLevel} active={micOn} label={tr.audio.level} />
              </div>
            )}
            {micOn && micStatus && (
              <p className="caption" role="status" data-testid="mic-status">
                {micStatus}
              </p>
            )}
            {(state.lastError ?? micError) && (
              <p className="alert-error" role="alert">
                {errorText(micError ?? state.lastError?.code ?? "default")}
              </p>
            )}
            <section className="card" aria-label="Konuşma metni">
              <div className="transcript" aria-live="polite">
                {state.transcript.length === 0 && <p className="muted">{tr.live.transcriptEmpty}</p>}
                {state.transcript.map((line) => (
                  <div key={line.id} className="line" data-final={line.final}>
                    <strong>{line.speaker === "user" ? tr.live.you : tr.live.assistant}</strong> {line.text}
                  </div>
                ))}
              </div>
            </section>
            {textInput && (
              <form className="row" onSubmit={(e) => void sendText(e)} aria-label={tr.live.testInput}>
                <input
                  ref={textRef}
                  className="input"
                  style={{ flex: 1 }}
                  placeholder={tr.live.testHint}
                  aria-label={tr.live.testInput}
                  maxLength={500}
                  disabled={!sessionActive}
                />
                <button type="submit" className="btn" disabled={!sessionActive}>
                  {tr.live.send}
                </button>
              </form>
            )}
          </div>
          <aside className="stack">
            {sessionActive && state.capabilities?.tool_calling === false && (
              <p className="alert-error" role="alert" data-testid="no-tools-notice">
                {tr.live.noToolsNotice}
              </p>
            )}
            {sessionActive && state.capabilities?.tool_mode === "responses_delegation" && (
              <p className="caption" data-testid="delegation-notice">
                {tr.live.delegationNotice}
              </p>
            )}
            {state.approvals.map((approval) => (
              <ApprovalCard key={approval.approval_id} approval={approval} onDecide={decide} />
            ))}
            <section className="card stack" aria-labelledby="tools-title">
              <strong id="tools-title">{tr.live.tools}</strong>
              {state.tools.length === 0 && <span className="muted">—</span>}
              {state.tools.map((tool) => (
                <div key={tool.callId} className="row">
                  <code className="caption">{tool.toolName}</code>
                  <span>{tr.live.toolStatus[tool.status]}</span>
                  {tool.errorCode && <span className="caption">{tool.errorCode}</span>}
                  {tool.stages.length > 0 && (
                    <span className="caption" data-testid="tool-stages">
                      {tool.stages.map((stage) => tr.live.toolStage[stage] ?? stage).join(" → ")}
                    </span>
                  )}
                </div>
              ))}
            </section>
            <TasksPanel tasks={state.tasks} />
            <EmotionIndicator
              status={state.emotionStatus}
              observation={state.emotionObservation}
              onOpenSettings={onOpenSettings}
            />
          </aside>
        </div>
      </div>
      <div className="toolbar" role="toolbar" aria-label="Oturum kontrolleri">
        {sessionActive ? (
          <button type="button" className="btn btn-danger" disabled={busy} onClick={() => void stop()}>
            {tr.live.stop}
          </button>
        ) : (
          !isLive && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy || state.connection !== "open" || !model}
              onClick={() => void start()}
            >
              {tr.live.start}
            </button>
          )
        )}
        <button
          type="button"
          className="btn"
          disabled={!sessionActive || micStarting}
          aria-pressed={micOn}
          onClick={() => void toggleMic()}
        >
          {micOn ? tr.live.micOff : tr.live.micOn}
        </button>
        {!sessionActive && <span className="caption">{tr.audio.micHint}</span>}
        <button type="button" className="btn" disabled={!sessionActive} onClick={() => void interrupt()}>
          {tr.live.interrupt}
        </button>
      </div>
    </div>
  );
}
