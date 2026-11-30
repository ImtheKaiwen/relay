/**
 * Audio device discovery, permission state and device preferences.
 *
 * Labels are empty until the user has granted microphone access once (browser privacy rule);
 * `labelsHidden` tells the UI so it can explain this instead of showing blank names.
 * Choices persist through shared/state/preferences.ts.
 */
export interface AudioDevice {
  id: string;
  label: string;
}

export interface DeviceList {
  inputs: AudioDevice[];
  outputs: AudioDevice[];
  labelsHidden: boolean;
  /** Name of the device Windows currently uses by default, when the browser tells. */
  inputDefault?: string | null;
  outputDefault?: string | null;
}

export type MicPermission = "granted" | "denied" | "prompt" | "unknown";

/** `navigator.mediaDevices` is undefined in insecure contexts and old runtimes. */
function currentMediaDevices(): MediaDevices | undefined {
  return (navigator as { mediaDevices?: MediaDevices }).mediaDevices;
}

export async function listAudioDevices(
  media: Pick<MediaDevices, "enumerateDevices"> | undefined = currentMediaDevices(),
): Promise<DeviceList> {
  if (typeof media?.enumerateDevices !== "function") {
    return { inputs: [], outputs: [], labelsHidden: true };
  }
  const devices = await media.enumerateDevices();
  const named = (kind: MediaDeviceKind, fallback: string): AudioDevice[] =>
    devices
      .filter((d) => d.kind === kind && d.deviceId !== "default" && d.deviceId !== "communications")
      .map((d, index) => ({ id: d.deviceId, label: d.label || `${fallback} ${String(index + 1)}` }));
  const audioDevices = devices.filter((d) => d.kind === "audioinput" || d.kind === "audiooutput");
  // The browser's "default" pseudo entry repeats a real device as "Default - <name>".
  const preferred = (kind: MediaDeviceKind): string | null => {
    const entry = devices.find((d) => d.kind === kind && d.deviceId === "default");
    return entry?.label.replace(/^[^-–]{1,20}[-–]\s*/, "") || null;
  };
  return {
    inputDefault: preferred("audioinput"),
    outputDefault: preferred("audiooutput"),
    inputs: named("audioinput", "Mikrofon"),
    outputs: named("audiooutput", "Hoparlör"),
    labelsHidden: audioDevices.length > 0 && audioDevices.every((d) => d.label === ""),
  };
}

export async function queryMicPermission(): Promise<MicPermission> {
  try {
    const status = await navigator.permissions.query({ name: "microphone" });
    return status.state;
  } catch {
    return "unknown";
  }
}

/** Calls back when a device is plugged in or removed. Returns the unsubscribe function. */
export function onDeviceChange(callback: () => void): () => void {
  const media = currentMediaDevices();
  if (typeof media?.addEventListener !== "function") return () => undefined;
  media.addEventListener("devicechange", callback);
  return () => {
    media.removeEventListener("devicechange", callback);
  };
}

/**
 * Browser audio processing vs the emotion model: noise suppression and auto gain change loudness and
 * spectral cues the SER model reads. `rawAudio` keeps echo cancellation (needed without headphones).
 */
export function processingConstraints(rawAudio: boolean): {
  echoCancellation: boolean;
  noiseSuppression: boolean;
  autoGainControl: boolean;
} {
  return { echoCancellation: true, noiseSuppression: !rawAudio, autoGainControl: !rawAudio };
}
