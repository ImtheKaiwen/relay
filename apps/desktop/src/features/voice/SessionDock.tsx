import { Button, MicState, Orb, type OrbVisual, VoiceDock, Waveform } from "@relay/ui";
import { Hand, Mic, MicOff, Play, Square } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import type { LevelRef } from "../../shared/audio/capture";
import { tr } from "../../shared/i18n/tr";
import { LevelMeter } from "../audio/LevelMeter";
import type { OrbState } from "./sessionReducer";
import type { SelectedModel, VoiceSession } from "./useVoiceSession";

interface Props {
  session: VoiceSession;
  model: SelectedModel;
  connectionOpen: boolean;
  /** Paid sessions start from the consent card in the garage; this takes the user there. */
  onPrepareLive?: (() => void) | undefined;
  extra?: ReactNode;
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

/** The voice bar shown on every page. Everything it does goes through `session`. */
export function SessionDock({ session, model, connectionOpen, onPrepareLive, extra }: Props) {
  const {
    state,
    micLevel,
    outputLevel,
    micStatus,
    micStarting,
    micOn,
    busy,
    sessionActive,
    isLive,
    orbState,
    interrupted,
    start,
    stop,
    toggleMic,
    interrupt,
  } = session;

  const audible = useAudible(outputLevel, sessionActive);
  const shownState: OrbState = audible && (orbState === "listening" || orbState === "processing") ? "speaking" : orbState;
  const speaking = shownState === "speaking";
  const level = speaking ? outputLevel : micLevel;
  const lastLine = state.transcript.at(-1);

  const connecting = busy && !sessionActive;
  // "Listening" would be untrue while the microphone is closed.
  const waitingForMic = sessionActive && !micOn && shownState === "listening";
  // A paid provider counts as connected only once it has confirmed the session.
  const awaitingProvider = sessionActive && state.sessionState === "connecting";
  const hearing = sessionActive && shownState === "listening" && state.stateReason === "speech_detected";
  const statusText =
    connecting || awaitingProvider
      ? tr.live.connecting
      : waitingForMic
        ? tr.live.sessionOpen
        : hearing
          ? tr.live.hearing
          : tr.live.orb[shownState];
  const visual: OrbVisual = connecting ? "thinking" : interrupted ? "interrupted" : waitingForMic ? "idle" : ORB[shownState];

  // gpt-realtime input transcription is off (it is billed separately): say so, or it looks broken.
  const ownWordsHidden = session.activeModel?.providerId === "openai-realtime-gateway";

  const hint = !sessionActive
    ? !model
      ? tr.live.pickModel
      : isLive
        ? tr.live.paidStartHint
        : tr.audio.micHint
    : !lastLine
      ? micOn
        ? ownWordsHidden
          ? tr.live.noOwnTranscript
          : tr.live.transcriptHint
        : tr.live.micOffHint
      : null;

  return (
    <VoiceDock
      emphasis={speaking || (micOn && shownState === "listening")}
      orb={<Orb state={visual} level={level} />}
      status={
        <p role="status" aria-live="polite" className="orb-status">
          {statusText}
        </p>
      }
      badge={<MicState on={micOn} label={micStarting ? tr.live.micStateOpening : micOn ? tr.live.micStateOn : tr.live.micStateOff} />}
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
          {!sessionActive && isLive && onPrepareLive && (
            <Button size="lg" onClick={onPrepareLive}>
              <Play aria-hidden="true" />
              {tr.live.prepareLive}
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
      extra={extra}
    />
  );
}
