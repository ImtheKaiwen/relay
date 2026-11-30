import { type SyntheticEvent, useCallback, useEffect, useRef, useState } from "react";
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
import { tr } from "../../shared/i18n/tr";
import { loadAudioPrefs } from "../../shared/state/preferences";
import type { ApprovalDecision } from "../approvals/ApprovalCard";
import { deriveOrbState } from "./sessionReducer";

export type SelectedModel = { providerId: string; modelId: string } | null;

/**
 * All behaviour of the live screen: the one microphone capture, assistant playback, session
 * start/stop/interrupt, approvals and the derived orb state. No markup. Audio frames and levels
 * stay in refs, so nothing here renders per audio frame.
 */
export function useVoiceSession(runtime: RuntimeController, model: SelectedModel) {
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
  // The model the running session was started with (Settings may change the saved choice later).
  const [startedModel, setStartedModel] = useState<SelectedModel>(null);
  // Brief visual acknowledgement of "interrupt"; not a runtime state.
  const [interrupted, setInterrupted] = useState(false);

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
        setStartedModel(model);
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
      // A count of zero says nothing to the speaker: dropped frames are shown only when there are some.
      setMicStatus(stats.dropped > 0 ? `${signal} · ${String(stats.dropped)} ${tr.audio.liveDropped}` : signal);
    }, 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, [micOn]);

  const interrupt = async () => {
    playbackRef.current?.flush();
    setInterrupted(true);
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

  useEffect(() => {
    if (!interrupted) return;
    const timer = window.setTimeout(() => {
      setInterrupted(false);
    }, 700);
    return () => {
      window.clearTimeout(timer);
    };
  }, [interrupted]);

  // Settings can change the speaker while this session stays alive; apply it on return.
  const applyOutputDevice = useCallback(() => {
    void playbackRef.current?.setOutputDevice(loadAudioPrefs().speakerDeviceId);
  }, []);

  const orbState = deriveOrbState(state, micError);

  return {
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
    activeModel: sessionActive ? (startedModel ?? model) : model,
    applyOutputDevice,
    start,
    stop,
    toggleMic,
    interrupt,
    sendText,
    decide,
  };
}

export type VoiceSession = ReturnType<typeof useVoiceSession>;
