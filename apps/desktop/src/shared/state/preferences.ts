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
}

const KEY = "relay.preferences.v1";
const DEFAULTS: Preferences = { theme: "system", onboardingCompleted: false, model: null };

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
