import { useCallback, useEffect, useMemo, useState } from "react";
import { modeFor, setModePayload } from "../features/emotion/mode";
import { Onboarding } from "../features/onboarding/Onboarding";
import { Splash } from "../features/splash/Splash";
import { createHostClient, type DesktopHostClient } from "../shared/api/hostClient";
import { loadPreferences, type Preferences, savePreferences } from "../shared/state/preferences";
import { Shell, type ShellRoute } from "./Shell";
import { useRuntime } from "./useRuntime";
import { useTheme } from "./useTheme";

export type Route = "splash" | "onboarding" | ShellRoute;

export function App({ host: injectedHost }: { host?: DesktopHostClient }) {
  const host = useMemo(() => injectedHost ?? createHostClient(), [injectedHost]);
  const [prefs, setPrefs] = useState<Preferences>(loadPreferences);
  const [route, setRoute] = useState<Route>("splash");
  const runtime = useRuntime(host);
  // Whether this installation offers emotion analysis at all (deployment policy).
  const [emotionOffered, setEmotionOffered] = useState(false);
  useEffect(() => {
    let alive = true;
    void host.appInfo().then(
      (info) => {
        if (alive) setEmotionOffered(info.emotionAllowed === true);
      },
      () => undefined,
    );
    return () => {
      alive = false;
    };
  }, [host]);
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
    else setRoute("garage");
  }, []);

  // Apply the remembered emotion permissions whenever the runtime connection opens - a runtime
  // restart resets the engine to `off`, which must not silently drop an opt-in already given.
  // The model loads here; nothing is analysed until a voice session sends audio.
  const { connection } = runtime.state;
  const { getClient } = runtime;
  useEffect(() => {
    const client = getClient();
    const { emotionMode } = loadPreferences();
    if (connection !== "open" || !client || emotionMode === "off") return;
    void client.request("emotion.set_mode", setModePayload(emotionMode)).catch(() => undefined);
  }, [connection, getClient]);

  if (route === "splash") return <Splash onDone={afterSplash} />;

  if (route === "onboarding") {
    return (
      <Onboarding
        offerEmotion={emotionOffered}
        onFinish={(consent) => {
          if (consent) {
            updatePrefs({ emotionAsked: true, emotionMode: modeFor(consent) });
            const client = getClient();
            if (client && consent.localAnalysis) {
              void client.request("emotion.set_mode", setModePayload(modeFor(consent))).catch(() => undefined);
            }
          }
          // In the browser the key lives on the server: there is nothing to enter.
          setRoute(host.kind === "web" ? "model" : "apiKey");
        }}
      />
    );
  }

  return (
    <Shell host={host} runtime={runtime} prefs={prefs} updatePrefs={updatePrefs} route={route} setRoute={setRoute} />
  );
}
