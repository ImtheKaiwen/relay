import { useCallback, useEffect, useRef, useState } from "react";
import { CaptureError, type LevelRef, startMicrophoneCapture } from "../../shared/audio/capture";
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

const TEST_SECONDS = 5;

interface TestState {
  running: boolean;
  level: number;
  frames: number;
  signalSeen: boolean;
  result: "idle" | "signal" | "silent" | "error";
  deviceLabel: string;
  error: string | null;
}

const IDLE: TestState = {
  running: false,
  level: 0,
  frames: 0,
  signalSeen: false,
  result: "idle",
  deviceLabel: "",
  error: null,
};

/** Functional device settings: microphone, speaker, permission, level meter (not a redesign). */
export function AudioDevices() {
  const [devices, setDevices] = useState<DeviceList>({ inputs: [], outputs: [], labelsHidden: true });
  const [permission, setPermission] = useState<MicPermission>("unknown");
  const [prefs, setPrefs] = useState<AudioPrefs>(() => loadAudioPrefs());
  const [test, setTest] = useState<TestState>(IDLE);
  const level = useRef<number>(0) as LevelRef;
  const stopTest = useRef<(() => Promise<void>) | null>(null);
  const sinkSupported = AudioPlayback.supportsSinkSelection();

  const refresh = useCallback(async () => {
    setDevices(await listAudioDevices().catch(() => ({ inputs: [], outputs: [], labelsHidden: true })));
    setPermission(await queryMicPermission());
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

  useEffect(
    () => () => {
      void stopTest.current?.();
    },
    [],
  );

  const update = (next: AudioPrefs) => {
    setPrefs(next);
    saveAudioPrefs(next);
  };

  const runTest = async () => {
    if (stopTest.current) return;
    setTest({ ...IDLE, running: true });
    let capture;
    try {
      capture = await startMicrophoneCapture(() => true, level, {
        deviceId: prefs.micDeviceId,
        rawAudio: prefs.rawAudio,
      });
    } catch (error) {
      const code = error instanceof CaptureError ? error.code : "MIC_UNAVAILABLE";
      setTest({ ...IDLE, result: "error", error: code });
      await refresh();
      return;
    }
    const active = capture;
    stopTest.current = async () => {
      stopTest.current = null;
      await active.stop();
    };
    const timer = window.setInterval(() => {
      const stats = active.stats();
      setTest((t) => ({
        ...t,
        level: level.current,
        frames: stats.frames,
        signalSeen: stats.signalSeen,
        deviceLabel: stats.deviceLabel,
      }));
    }, 100);
    await new Promise((resolve) => window.setTimeout(resolve, TEST_SECONDS * 1000));
    window.clearInterval(timer);
    const final = active.stats();
    await active.stop();
    stopTest.current = null;
    setTest({
      running: false,
      level: 0,
      frames: final.frames,
      signalSeen: final.signalSeen,
      result: final.frames === 0 ? "error" : final.signalSeen ? "signal" : "silent",
      deviceLabel: final.deviceLabel,
      error: final.frames === 0 ? "MIC_UNAVAILABLE" : null,
    });
    await refresh(); // labels become available after the first permitted capture
  };

  const micMissing = prefs.micDeviceId !== null && !devices.inputs.some((d) => d.id === prefs.micDeviceId);
  const speakerMissing =
    prefs.speakerDeviceId !== null && !devices.outputs.some((d) => d.id === prefs.speakerDeviceId);

  return (
    <section className="card stack" aria-labelledby="s-audio">
      <h2 id="s-audio">{tr.audio.title}</h2>
      <p className="caption">{tr.audio.headphones}</p>

      <label className="stack">
        <span>{tr.audio.microphone}</span>
        <select
          className="input"
          value={micMissing ? "" : (prefs.micDeviceId ?? "")}
          onChange={(e) => {
            update({ ...prefs, micDeviceId: e.target.value || null });
          }}
        >
          <option value="">{tr.audio.systemDefault}</option>
          {devices.inputs.map((d) => (
            <option key={d.id} value={d.id}>
              {d.label}
            </option>
          ))}
        </select>
      </label>
      {micMissing && (
        <p className="alert-error" role="alert">
          {tr.audio.micMissing}
        </p>
      )}

      <label className="stack">
        <span>{tr.audio.speaker}</span>
        <select
          className="input"
          disabled={!sinkSupported}
          value={speakerMissing ? "" : (prefs.speakerDeviceId ?? "")}
          onChange={(e) => {
            update({ ...prefs, speakerDeviceId: e.target.value || null });
          }}
        >
          <option value="">{tr.audio.systemDefault}</option>
          {devices.outputs.map((d) => (
            <option key={d.id} value={d.id}>
              {d.label}
            </option>
          ))}
        </select>
      </label>
      {!sinkSupported && <p className="caption">{tr.audio.sinkUnsupported}</p>}
      {speakerMissing && <p className="caption">{tr.audio.speakerMissing}</p>}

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

      <div className="row">
        <span>
          {tr.audio.permission}: {tr.audio.permissionStates[permission]}
        </span>
      </div>
      {devices.labelsHidden && devices.inputs.length > 0 && <p className="caption">{tr.audio.labelsHidden}</p>}
      {permission === "denied" && <p className="alert-error" role="alert">
          {errorText("MIC_DENIED")}
        </p>}
      {devices.inputs.length === 0 && <p className="caption">{tr.audio.noInputs}</p>}

      <div className="row">
        <button type="button" className="btn" disabled={test.running} onClick={() => void runTest()}>
          {test.running ? tr.audio.testing : tr.audio.test}
        </button>
        <progress
          max={1}
          value={test.level}
          aria-label={tr.audio.level}
          style={{ flex: 1 }}
          data-testid="mic-level"
        />
      </div>
      <p className="caption" aria-live="polite">
        {test.result === "signal" && `${tr.audio.resultSignal} (${test.deviceLabel})`}
        {test.result === "silent" && tr.audio.resultSilent}
        {test.result === "error" && errorText(test.error ?? "MIC_UNAVAILABLE")}
        {test.running && `${tr.audio.frames}: ${String(test.frames)}`}
      </p>
    </section>
  );
}
