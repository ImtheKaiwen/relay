/**
 * Non-secret UI preferences only (theme, onboarding progress, last model choice).
 * Never store API keys, tokens, transcripts, audio or emotion data here (04 §3).
 * Every access is wrapped: storage may be unavailable and the UI must still work.
 */
export type ThemePreference = "light" | "dark" | "system";

export interface Preferences {
  theme: ThemePreference;
  onboardingCompleted: boolean;
  model: { providerId: string; modelId: string } | null;
  /** The user's emotion permissions as a mode (re-applied after a runtime restart). */
  emotionMode: "off" | "visual_only" | "adaptive";
  /** The user has answered the current consent text (asked once). */
  emotionAsked: boolean;
}

const KEY = "relay.preferences.v1";
const DEFAULTS: Preferences = {
  theme: "system",
  onboardingCompleted: false,
  model: null,
  emotionMode: "off",
  emotionAsked: false,
};

function sanitize(value: unknown): Preferences {
  if (typeof value !== "object" || value === null) return DEFAULTS;
  const raw = value as Record<string, unknown>;
  const theme = raw.theme === "light" || raw.theme === "dark" || raw.theme === "system" ? raw.theme : "system";
  const model =
    typeof raw.model === "object" && raw.model !== null
      ? (raw.model as Record<string, unknown>)
      : null;
  return {
    theme,
    onboardingCompleted: raw.onboardingCompleted === true,
    emotionMode:
      raw.emotionMode === "visual_only" || (raw.emotionMode === "adaptive" && raw.emotionAsked === true)
        ? raw.emotionMode
        : "off",
    emotionAsked: raw.emotionAsked === true,
    model:
      model && typeof model.providerId === "string" && typeof model.modelId === "string"
        ? { providerId: model.providerId.slice(0, 128), modelId: model.modelId.slice(0, 128) }
        : null,
  };
}

export function loadPreferences(): Preferences {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? sanitize(JSON.parse(raw)) : DEFAULTS;
  } catch {
    return DEFAULTS;
  }
}

export function savePreferences(prefs: Preferences): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(sanitize(prefs)));
  } catch {
    /* storage unavailable: preferences simply do not persist */
  }
}


/** Audio device choices (ids only; never audio). Separate key so theme/model prefs are untouched. */
export interface AudioPrefs {
  /** null = system default device. */
  micDeviceId: string | null;
  speakerDeviceId: string | null;
  /** true: noise suppression and auto gain off (echo cancellation stays on). */
  rawAudio: boolean;
}

const AUDIO_KEY = "relay.audio.v1";
const AUDIO_DEFAULTS: AudioPrefs = { micDeviceId: null, speakerDeviceId: null, rawAudio: false };

export function loadAudioPrefs(): AudioPrefs {
  try {
    const raw = window.localStorage.getItem(AUDIO_KEY);
    if (!raw) return AUDIO_DEFAULTS;
    const value = JSON.parse(raw) as Record<string, unknown>;
    const id = (v: unknown): string | null => (typeof v === "string" && v ? v.slice(0, 256) : null);
    return {
      micDeviceId: id(value.micDeviceId),
      speakerDeviceId: id(value.speakerDeviceId),
      rawAudio: value.rawAudio === true,
    };
  } catch {
    return AUDIO_DEFAULTS;
  }
}

export function saveAudioPrefs(prefs: AudioPrefs): void {
  try {
    window.localStorage.setItem(AUDIO_KEY, JSON.stringify(prefs));
  } catch {
    /* storage unavailable: choices only last for this run */
  }
}

/** Window layout choices (no content). Separate key, so older preferences stay untouched. */
export interface LayoutPrefs {
  sidebarOpen: boolean;
  panelOpen: boolean;
  panelWidth: number;
}

const LAYOUT_KEY = "relay.layout.v1";

/** First run: a wide window gets the labelled sidebar, a small one the icon rail. */
export function loadLayout(windowWidth: number): LayoutPrefs {
  const defaults: LayoutPrefs = { sidebarOpen: windowWidth >= 1200, panelOpen: false, panelWidth: 352 };
  try {
    const raw = window.localStorage.getItem(LAYOUT_KEY);
    if (!raw) return defaults;
    const value = JSON.parse(raw) as Record<string, unknown>;
    const width = typeof value.panelWidth === "number" && Number.isFinite(value.panelWidth) ? value.panelWidth : 352;
    return {
      sidebarOpen: typeof value.sidebarOpen === "boolean" ? value.sidebarOpen : defaults.sidebarOpen,
      panelOpen: value.panelOpen === true,
      panelWidth: Math.min(560, Math.max(280, Math.round(width))),
    };
  } catch {
    return defaults;
  }
}

export function saveLayout(layout: LayoutPrefs): void {
  try {
    window.localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout));
  } catch {
    /* storage unavailable: the layout only lasts for this run */
  }
}
