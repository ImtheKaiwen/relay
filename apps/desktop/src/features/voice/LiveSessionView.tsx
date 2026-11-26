import { Badge, Button, DashboardLayout, MicState, Orb, type OrbVisual, SidePanel, toast, VehicleStage, VoiceDock, Waveform } from "@relay/ui";
import { Hand, Mic, MicOff, Play, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { LevelRef } from "../../shared/audio/capture";
import { errorText, tr } from "../../shared/i18n/tr";
import { ApprovalCard } from "../approvals/ApprovalCard";
import { LevelMeter } from "../audio/LevelMeter";
import { EmotionIndicator } from "../emotion/EmotionIndicator";
import { LiveTestConsent } from "../live/LiveTestConsent";
import { TasksPanel } from "../tasks/TasksPanel";
import { ToolActivityList } from "./ToolActivityList";
import { TranscriptList } from "./TranscriptList";
import type { OrbState } from "./sessionReducer";
import type { SelectedModel, VoiceSession } from "./useVoiceSession";

interface Props {
  session: VoiceSession;
  model: SelectedModel;
  connectionOpen: boolean;
  onOpenSettings?: (() => void) | undefined;
}

const ORB: Record<OrbState, OrbVisual> = {
  disconnected: "off",
  permission: "off",
  idle: "idle",
  listening: "listening",
  processing: "thinking",
  speaking: "speaking",
  approval: "approval",
  error: "error",
};

/**
 * True while reply audio is still playing. The runtime can report "listening" again before the
 * queued audio has finished, so the visuals also follow the playback level. Polled a few times a
 * second and only a change re-renders; no audio frame does.
 */
function useAudible(level: LevelRef, active: boolean): boolean {
  const [audible, setAudible] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      setAudible(level.current > 0.01);
    }, 120);
    return () => {
      window.clearInterval(timer);
    };
  }, [level, active]);
  return active && audible;
}

/**
 * Presentation of the dashboard. Everything it does goes through `session`; a task counts as
 * saved only when the runtime reports the tool succeeded, never because the assistant said so.
 */
export function LiveSessionView({ session, model, connectionOpen, onOpenSettings }: Props) {
  const {
    state,
    micLevel,
    outputLevel,
    micStatus,
    micStarting,
    micOn,
    micError,
    busy,
    textRef,
    sessionActive,
    isFake,
    catalogEntry,
    isLive,
    textInput,
    orbState,
    interrupted,
    start,
    stop,
    toggleMic,
    interrupt,
    sendText,
    decide,
  } = session;

  const audible = useAudible(outputLevel, sessionActive);
  const shownState: OrbState =
    audible && (orbState === "listening" || orbState === "processing") ? "speaking" : orbState;
  const speaking = shownState === "speaking";
  const visual: OrbVisual = interrupted ? "interrupted" : ORB[shownState];
  const level = speaking ? outputLevel : micLevel;
  const lastLine = state.transcript.at(-1);
  const error = state.lastError ?? micError;
  const limitReached = state.lastStopReason === "live_limit_reached";
  const consent = isLive && !sessionActive && catalogEntry && model ? { catalogEntry, model } : null;

  // One notification per task the runtime verified as saved.
  const announced = useRef<Set<string> | null>(null);
  useEffect(() => {
    const saved = state.tools.filter((t) => t.toolName === "tasks.add" && t.status === "succeeded");
    if (announced.current === null) {
      announced.current = new Set(saved.map((t) => t.callId));
      return;
    }
    for (const tool of saved) {
      if (announced.current.has(tool.callId)) continue;
      announced.current.add(tool.callId);
      const title = typeof tool.target.title === "string" ? tool.target.title : undefined;
      toast({ title: tr.live.taskSaved, ...(title ? { description: title } : {}) });
    }
  }, [state.tools]);

  const connecting = busy && !sessionActive;
  // "Listening" would be untrue while the microphone is closed.
  const waitingForMic = sessionActive && !micOn && shownState === "listening";
  const statusText = connecting
    ? tr.live.connecting
    : waitingForMic
      ? tr.live.sessionOpen
      : tr.live.orb[shownState];
  const orbVisual: OrbVisual = connecting ? "thinking" : waitingForMic && !interrupted ? "idle" : visual;

  const hint = !sessionActive
    ? isLive
      ? tr.live.paidStartHint
      : tr.audio.micHint
    : !lastLine
      ? micOn
        ? tr.live.transcriptHint
        : tr.live.micOffHint
      : null;

  return (
    <DashboardLayout
      stage={
        <VehicleStage
          overlay={
            consent || limitReached || error || isFake ? (
              <>
                {isFake && <Badge tone="warning">{tr.live.fakeBadge}</Badge>}
                {limitReached && (
                  <p className="badge badge-warning" role="status">
                    {tr.liveTest.limitReached}
                  </p>
                )}
                {error && (
                  <p className="alert-error" role="alert">
                    {errorText(micError ?? state.lastError?.code ?? "default")}
                  </p>
                )}
                {consent && (
                  <LiveTestConsent
                    provider={consent.catalogEntry}
                    modelId={consent.model.modelId}
                    disabled={busy || !connectionOpen}
                    onStart={(consent) => void start(consent)}
                  />
                )}
              </>
            ) : undefined
          }
        />
      }
      dock={
        <VoiceDock
          emphasis={speaking || (micOn && shownState === "listening")}
          orb={<Orb state={orbVisual} level={level} />}
          status={
            <p role="status" aria-live="polite" className="orb-status">
              {statusText}
            </p>
          }
          badge={
            <MicState
              on={micOn}
              label={micStarting ? tr.live.micStateOpening : micOn ? tr.live.micStateOn : tr.live.micStateOff}
            />
          }
          detail={
            hint ?? (
              <p data-testid="last-line">
                <strong>{lastLine?.speaker === "user" ? tr.live.you : tr.live.assistant}:</strong> {lastLine?.text}
              </p>
            )
          }
          waveform={<Waveform level={level} active={micOn || speaking} />}
          controls={
            <>
              {!sessionActive && !isLive && (
                <Button size="lg" disabled={busy || !connectionOpen || !model} onClick={() => void start()}>
                  <Play aria-hidden="true" />
                  {tr.live.start}
                </Button>
              )}
              <Button
                size="lg"
                variant={micOn ? "default" : "outline"}
                disabled={!sessionActive || micStarting}
                aria-pressed={micOn}
                onClick={() => void toggleMic()}
              >
                {micOn ? <MicOff aria-hidden="true" /> : <Mic aria-hidden="true" />}
                {micOn ? tr.live.micOff : tr.live.micOn}
              </Button>
              <Button size="lg" variant="outline" disabled={!sessionActive} onClick={() => void interrupt()}>
                <Hand aria-hidden="true" />
                {tr.live.interrupt}
              </Button>
              {sessionActive && (
                <Button size="lg" variant="outline" disabled={busy} onClick={() => void stop()}>
                  <Square aria-hidden="true" />
                  {tr.live.stop}
                </Button>
              )}
              {micStarting && (
                <span className="caption" role="status">
                  {tr.audio.micStarting}
                </span>
              )}
              {micOn && (
                <span className="dock-mic">
                  <LevelMeter level={micLevel} active={micOn} label={tr.audio.level} />
                  {micStatus && (
                    <span className="caption" role="status" data-testid="mic-status">
                      {micStatus}
                    </span>
                  )}
                </span>
              )}
            </>
          }
        />
      }
      side={
        <SidePanel
          top={
            state.approvals.length > 0 ||
            (sessionActive && (state.capabilities?.tool_calling === false || state.capabilities?.tool_mode === "responses_delegation")) ? (
              <>
                {state.approvals.map((approval) => (
                  <ApprovalCard key={approval.approval_id} approval={approval} onDecide={decide} />
                ))}
                {sessionActive && state.capabilities?.tool_calling === false && (
                  <p className="alert-error" role="alert" data-testid="no-tools-notice">
                    {tr.live.noToolsNotice}
                  </p>
                )}
                {sessionActive && state.capabilities?.tool_mode === "responses_delegation" && (
                  <p className="note" data-testid="delegation-notice">
                    {tr.live.delegationNotice}
                  </p>
                )}
              </>
            ) : undefined
          }
          tabs={[
            { id: "tasks", label: tr.live.tasks, count: state.tasks.length, content: <TasksPanel tasks={state.tasks} /> },
            { id: "activity", label: tr.live.activityTab, count: state.tools.length, content: <ToolActivityList tools={state.tools} /> },
            {
              id: "transcript",
              label: tr.live.transcriptTab,
              content: (
                <div className="stack">
                  <TranscriptList lines={state.transcript} />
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
              ),
            },
          ]}
          footer={
            <EmotionIndicator status={state.emotionStatus} observation={state.emotionObservation} onOpenSettings={onOpenSettings} />
          }
        />
      }
    />
  );
}
