import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { EmotionConsentValue } from "../features/emotion/EmotionConsent";
import { Onboarding } from "../features/onboarding/Onboarding";
import { EMOTION_CONSENT_VERSION } from "../features/settings/Settings";
import { Splash } from "../features/splash/Splash";
import { createHostClient, type DesktopHostClient } from "../shared/api/hostClient";
import { loadPreferences, type Preferences, savePreferences } from "../shared/state/preferences";
import { Shell } from "./Shell";
import { useRuntime } from "./useRuntime";
import { useTheme } from "./useTheme";

export type Route = "splash" | "onboarding" | "apiKey" | "model" | "live" | "settings";

export function App({ host: injectedHost }: { host?: DesktopHostClient }) {
  const host = useMemo(() => injectedHost ?? createHostClient(), [injectedHost]);
  const [prefs, setPrefs] = useState<Preferences>(loadPreferences);
  const [route, setRoute] = useState<Route>("splash");
  const runtime = useRuntime(host);
  const pendingEmotion = useRef<EmotionConsentValue | null>(null);
  useTheme(prefs.theme);

  const updatePrefs = useCallback((patch: Partial<Preferences>) => {
    setPrefs((current) => {
      const next = { ...current, ...patch };
      savePreferences(next);
      return next;
    });
  }, []);

  const afterSplash = useCallback(() => {
    const current = loadPreferences();
    if (!current.onboardingCompleted) setRoute("onboarding");
    else if (!current.model) setRoute("model");
    else setRoute("live");
  }, []);

  // Apply the user's emotion opt-in (onboarding, or the last Settings choice) whenever the runtime
  // connection opens - a runtime restart resets the engine to `off`, which must not silently drop
  // an opt-in the user already gave. Local analysis only; nothing is sent to the provider.
  const { connection } = runtime.state;
  const { getClient } = runtime;
  useEffect(() => {
    const consent = pendingEmotion.current;
    const client = getClient();
    const remembered = loadPreferences().emotionMode === "visual_only";
    if (connection !== "open" || !client || !(consent?.localAnalysis || remembered)) return;
    if (consent?.localAnalysis) updatePrefs({ emotionMode: "visual_only" });
    pendingEmotion.current = null;
    void client
      .request("emotion.set_mode", {
        mode: "visual_only",
        consent_version: EMOTION_CONSENT_VERSION,
        local_analysis_consent: true,
        share_with_provider_consent: false,
      })
      .catch(() => undefined);
  }, [connection, getClient, updatePrefs]);

  if (route === "splash") return <Splash onDone={afterSplash} />;

  if (route === "onboarding") {
    return (
      <Onboarding
        onFinish={(consent) => {
          pendingEmotion.current = consent;
          setRoute("apiKey");
        }}
      />
    );
  }

  return (
    <Shell host={host} runtime={runtime} prefs={prefs} updatePrefs={updatePrefs} route={route} setRoute={setRoute} />
  );
}
