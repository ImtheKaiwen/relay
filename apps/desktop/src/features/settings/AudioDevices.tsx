import { ChevronDown } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  CaptureError,
  createSyntheticToneStream,
  type LevelRef,
  startMicrophoneCapture,
} from "../../shared/audio/capture";
import {
  type DeviceList,
  listAudioDevices,
  type MicPermission,
  onDeviceChange,
  queryMicPermission,
} from "../../shared/audio/devices";
import { AudioPlayback } from "../../shared/audio/playback";
import { errorText, tr } from "../../shared/i18n/tr";
import { type AudioPrefs, loadAudioPrefs, saveAudioPrefs } from "../../shared/state/preferences";
import { LevelMeter } from "../audio/LevelMeter";

const TEST_SECONDS = 5;

/** The entry that follows Windows, naming the device it currently means when that is known. */
function defaultLabel(name: string | null | undefined): string {
  return name ? `${tr.audio.systemDefault} — ${name}` : tr.audio.systemDefault;
}

type Kind = "mic" | "self";

interface Outcome {
  kind: Kind;
  ok: boolean;
  frames: number;
  peak: number;
  signalSeen: boolean;
  deviceLabel: string;
  contextState: string;
  trackMuted: boolean;
  error: string | null;
}

interface Progress {
  phase: "idle" | "waiting_permission" | "listening";
  kind: Kind;
  elapsed: number;
  frames: number;
}

const NO_PROGRESS: Progress = { phase: "idle", kind: "mic", elapsed: 0, frames: 0 };

/** Functional device settings: microphone, speaker, permission, level meter (not a redesign). */
export function AudioDevices({ liveMicrophone = false }: { liveMicrophone?: boolean }) {
  // While a session captures the microphone, no second capture is opened for the level test.
  const [devices, setDevices] = useState<DeviceList>({ inputs: [], outputs: [], labelsHidden: true });
  const [permission, setPermission] = useState<MicPermission>("unknown");
  const [prefs, setPrefs] = useState<AudioPrefs>(() => loadAudioPrefs());
  const [progress, setProgress] = useState<Progress>(NO_PROGRESS);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const level = useRef<number>(0) as LevelRef;
  const running = useRef(false);
  const sinkSupported = AudioPlayback.supportsSinkSelection();

  const reload = useCallback(() => {
    void Promise.all([
      listAudioDevices().catch(() => ({ inputs: [], outputs: [], labelsHidden: true })),
      queryMicPermission(),
    ]).then(([list, state]) => {
      setDevices(list);
      setPermission(state);
    });
  }, []);

  useEffect(() => {
    let active = true;
    const load = () => {
      void Promise.all([
        listAudioDevices().catch(() => ({ inputs: [], outputs: [], labelsHidden: true })),
        queryMicPermission(),
      ]).then(([list, state]) => {
        if (!active) return;
        setDevices(list);
        setPermission(state);
      });
    };
    load();
    const unsubscribe = onDeviceChange(load);
    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  const update = (next: AudioPrefs) => {
    setPrefs(next);
    saveAudioPrefs(next);
  };

  const runTest = async (kind: Kind) => {
    if (running.current) return;
    running.current = true;
    setOutcome(null);
    setProgress({ phase: "waiting_permission", kind, elapsed: 0, frames: 0 });
    const tone = kind === "self" ? createSyntheticToneStream() : null;
    let capture;
    try {
      capture = await startMicrophoneCapture(() => true, level, {
        deviceId: prefs.micDeviceId,
        rawAudio: prefs.rawAudio,
        ...(tone ? { stream: tone.stream } : {}),
      });
    } catch (error) {
      await tone?.close();
      running.current = false;
      setProgress(NO_PROGRESS);
      setOutcome({
        kind,
        ok: false,
        frames: 0,
        peak: 0,
        signalSeen: false,
        deviceLabel: "",
        contextState: "",
        trackMuted: false,
        error: error instanceof CaptureError ? error.code : "MIC_UNAVAILABLE",
      });
      reload();
      return;
    }
    const startedAt = performance.now();
    setProgress({ phase: "listening", kind, elapsed: 0, frames: 0 });
    const timer = window.setInterval(() => {
      const stats = capture.stats();
      setProgress({
        phase: "listening",
        kind,
        elapsed: Math.min(TEST_SECONDS, (performance.now() - startedAt) / 1000),
        frames: stats.frames,
      });
    }, 200);
    await new Promise((resolve) => window.setTimeout(resolve, TEST_SECONDS * 1000));
    window.clearInterval(timer);
    const final = capture.stats();
    await capture.stop();
    await tone?.close();
    running.current = false;
    setProgress(NO_PROGRESS);
    const ok = final.frames > 0 && final.signalSeen;
    setOutcome({
      kind,
      ok,
      frames: final.frames,
      peak: final.peak,
      signalSeen: final.signalSeen,
      deviceLabel: final.deviceLabel,
      contextState: final.contextState,
      trackMuted: final.trackMuted,
      error: final.frames === 0 ? "MIC_UNAVAILABLE" : null,
    });
    reload(); // labels become available after the first permitted capture
  };

  const micMissing = prefs.micDeviceId !== null && !devices.inputs.some((d) => d.id === prefs.micDeviceId);
  const speakerMissing =
    prefs.speakerDeviceId !== null && !devices.outputs.some((d) => d.id === prefs.speakerDeviceId);
  const busy = progress.phase !== "idle";

  return (
    <section className="card stack" aria-labelledby="s-audio">
      <h3 id="s-audio">{tr.audio.title}</h3>
      <p className="caption">{tr.audio.headphones}</p>

      <div className="field">
        <label className="field-label" htmlFor="audio-input">
          {tr.audio.microphone}
        </label>
        <span className="select-wrap">
          <select
            id="audio-input"
            className="input"
            value={micMissing ? "" : (prefs.micDeviceId ?? "")}
            onChange={(e) => {
              update({ ...prefs, micDeviceId: e.target.value || null });
            }}
          >
            <option value="">{defaultLabel(devices.inputDefault)}</option>
            {devices.inputs
              .filter((d) => d.id !== "")
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label}
                </option>
              ))}
          </select>
          <ChevronDown size={16} aria-hidden="true" />
        </span>
        {micMissing && (
          <p className="alert-error" role="alert">
            {tr.audio.micMissing}
          </p>
        )}
      </div>

      <div className="field">
        <label className="field-label" htmlFor="audio-output">
          {tr.audio.speaker}
        </label>
        <span className="select-wrap">
          <select
            id="audio-output"
            className="input"
            disabled={!sinkSupported}
            value={speakerMissing ? "" : (prefs.speakerDeviceId ?? "")}
            onChange={(e) => {
              update({ ...prefs, speakerDeviceId: e.target.value || null });
            }}
          >
            <option value="">{defaultLabel(devices.outputDefault)}</option>
            {devices.outputs
              .filter((d) => d.id !== "")
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.label}
                </option>
              ))}
          </select>
          <ChevronDown size={16} aria-hidden="true" />
        </span>
        {!sinkSupported && <p className="caption">{tr.audio.sinkUnsupported}</p>}
        {speakerMissing && <p className="caption">{tr.audio.speakerMissing}</p>}
      </div>

      <div className="field">
        <label className="row">
          <input
            type="checkbox"
            checked={prefs.rawAudio}
            onChange={(e) => {
              update({ ...prefs, rawAudio: e.target.checked });
            }}
          />
          <span>{tr.audio.rawAudio}</span>
        </label>
        <p className="caption">{tr.audio.rawAudioNote}</p>
      </div>

      <div className="field-section">
        <span>
          {tr.audio.permission}: {tr.audio.permissionStates[permission]}
        </span>
        {devices.labelsHidden && devices.inputs.length > 0 && <p className="caption">{tr.audio.labelsHidden}</p>}
        {permission === "denied" && (
          <p className="alert-error" role="alert">
            {errorText("MIC_DENIED")}
          </p>
        )}
        {devices.inputs.length === 0 && <p className="caption">{tr.audio.noInputs}</p>}
      </div>

      <div className="row">
        {liveMicrophone && (
          <p className="note" data-testid="mic-test-blocked">
            Canlı oturum mikrofonu kullanıyor: seviye testi için önce mikrofonu kapatın. Cihaz
            değişikliği mikrofon kapatılıp açılınca geçerli olur.
          </p>
        )}
        <button type="button" className="btn btn-primary" disabled={busy || liveMicrophone} onClick={() => void runTest("mic")}>
          {progress.phase !== "idle" && progress.kind === "mic" ? tr.audio.testing : tr.audio.test}
        </button>
        <LevelMeter level={level} active={progress.phase === "listening"} label={tr.audio.level} />
      </div>

      <p className="caption" aria-live="polite" data-testid="test-phase">
        {progress.phase === "waiting_permission" && tr.audio.permissionPending}
        {progress.phase === "listening" &&
          `${tr.audio.listening} · ${progress.elapsed.toFixed(1)}/${String(TEST_SECONDS)} sn · ${tr.audio.frames}: ${String(progress.frames)}`}
      </p>

      {outcome && (
        <div className="stack" data-testid="test-result" aria-live="polite">
          {outcome.error ? (
            <p className="alert-error" role="alert">
              {errorText(outcome.error)}
            </p>
          ) : outcome.ok ? (
            <p>{outcome.kind === "self" ? tr.audio.selfTestOk : tr.audio.resultSignal}</p>
          ) : (
            <p className="alert-error" role="alert">
              {outcome.kind === "self" ? tr.audio.selfTestFail : tr.audio.resultSilent}
            </p>
          )}
          <p className="caption">
            {tr.audio.frames}: {outcome.frames} · {tr.audio.peakLabel}: {Math.round(outcome.peak * 100)}% ·{" "}
            {tr.audio.contextLabel}: {outcome.contextState || "—"}
            {outcome.deviceLabel ? ` · ${outcome.deviceLabel}` : ""}
          </p>
          {outcome.trackMuted && <p className="caption">{tr.audio.mutedWarning}</p>}
        </div>
      )}

      <details>
        <summary>{tr.audio.selfTest}</summary>
        <div className="stack">
          <p className="caption">{tr.audio.selfTestNote}</p>
          <div>
            <button type="button" className="btn" disabled={busy || liveMicrophone} onClick={() => void runTest("self")}>
              {tr.audio.selfTest}
            </button>
          </div>
        </div>
      </details>
    </section>
  );
}
