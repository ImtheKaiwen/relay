import { Panel, Row, Stack } from "@relay/ui";
import { errorText, tr } from "../../shared/i18n/tr";
import { ApprovalCard } from "../approvals/ApprovalCard";
import { LevelMeter } from "../audio/LevelMeter";
import { EmotionIndicator } from "../emotion/EmotionIndicator";
import { LiveTestConsent } from "../live/LiveTestConsent";
import { TasksPanel } from "../tasks/TasksPanel";
import type { SelectedModel, VoiceSession } from "./useVoiceSession";
import { VoiceOrb } from "./VoiceOrb";

interface Props {
  session: VoiceSession;
  model: SelectedModel;
  connectionOpen: boolean;
  onOpenSettings?: (() => void) | undefined;
}

/** Presentation of the live screen. Everything it does goes through `session`. */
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
    start,
    stop,
    toggleMic,
    interrupt,
    sendText,
    decide,
  } = session;

  return (
    <div className="app-shell">
      <div className="page">
        {isFake && (
          <p className="badge badge-warning" style={{ marginBottom: "1rem" }}>
            {tr.live.fakeBadge}
          </p>
        )}
        <div className="live-grid">
          <Stack>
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
                disabled={busy || !connectionOpen}
                onStart={(consent) => void start(consent)}
              />
            )}
            {micStarting && (
              <p className="caption" role="status">
                {tr.audio.micStarting}
              </p>
            )}
            {micOn && (
              <Row>
                <LevelMeter level={micLevel} active={micOn} label={tr.audio.level} />
              </Row>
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
            <Panel aria-label="Konuşma metni">
              <div className="transcript" aria-live="polite">
                {state.transcript.length === 0 && <p className="muted">{tr.live.transcriptEmpty}</p>}
                {state.transcript.map((line) => (
                  <div key={line.id} className="line" data-final={line.final}>
                    <strong>{line.speaker === "user" ? tr.live.you : tr.live.assistant}</strong> {line.text}
                  </div>
                ))}
              </div>
            </Panel>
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
          </Stack>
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
            <Panel className="stack" aria-labelledby="tools-title">
              <strong id="tools-title">{tr.live.tools}</strong>
              {state.tools.length === 0 && <span className="muted">—</span>}
              {state.tools.map((tool) => (
                <Row key={tool.callId}>
                  <code className="caption">{tool.toolName}</code>
                  <span>{tr.live.toolStatus[tool.status]}</span>
                  {tool.errorCode && <span className="caption">{tool.errorCode}</span>}
                  {tool.stages.length > 0 && (
                    <span className="caption" data-testid="tool-stages">
                      {tool.stages.map((stage) => tr.live.toolStage[stage] ?? stage).join(" → ")}
                    </span>
                  )}
                </Row>
              ))}
            </Panel>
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
              disabled={busy || !connectionOpen || !model}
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
