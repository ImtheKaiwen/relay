import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiKeySetup } from "../features/credentials/ApiKeySetup";
import type { EmotionConsentValue } from "../features/emotion/EmotionConsent";
import { ModelSelection } from "../features/models/ModelSelection";
import { Onboarding } from "../features/onboarding/Onboarding";
import { Recovery } from "../features/recovery/Recovery";
import { EMOTION_CONSENT_VERSION, Settings } from "../features/settings/Settings";
import { Splash } from "../features/splash/Splash";
import { LiveSession } from "../features/voice/LiveSession";
import { createHostClient, type DesktopHostClient } from "../shared/api/hostClient";
import { tr } from "../shared/i18n/tr";
import { loadPreferences, type Preferences, savePreferences } from "../shared/state/preferences";
import { selectionIssue } from "../shared/state/selection";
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
  const { getClient, refreshCatalog } = runtime;
  const catalogReady = connection === "open" && runtime.state.catalog.length > 0;
  const issue = selectionIssue(prefs.model, runtime.state.catalog, catalogReady);

  // Entering the model screen always asks for a fresh catalog (the key may have changed).
  useEffect(() => {
    if (route === "model" || route === "settings") refreshCatalog();
  }, [route, refreshCatalog]);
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

  const restartRuntime = () => {
    void host.restartRuntime().catch(() => undefined);
    runtime.reconnect();
  };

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

  const runtimeDown = runtime.state.connection === "unavailable" || runtime.state.connection === "auth_failed";

  return (
    <div className="app-shell">
      {host.kind === "mock" && (
        <div className="banner" role="note">
          {tr.mock.banner}
        </div>
      )}
      <header className="topbar">
        <span className="brand">{tr.appName}</span>
        <nav className="row" aria-label="Ana gezinme">
          {prefs.model && (
            <button type="button" className="btn btn-ghost" onClick={() => setRoute("model")}>
              <code className="caption">{prefs.model.modelId}</code>
            </button>
          )}
          {route !== "live" && prefs.model && (
            <button type="button" className="btn" onClick={() => setRoute("live")}>
              Canlı
            </button>
          )}
          <button type="button" className="btn" onClick={() => setRoute("settings")}>
            {tr.common.settings}
          </button>
        </nav>
      </header>
      {runtimeDown && route !== "settings" && (
        <div className="page" style={{ flex: "none" }}>
          <Recovery
            authFailed={runtime.state.connection === "auth_failed"}
            lastErrorCode={runtime.runtimeStatus?.last_error_code ?? null}
            onRetry={() => {
              void host.restartRuntime().catch(() => undefined);
              runtime.reconnect();
            }}
          />
        </div>
      )}
      {route === "apiKey" && (
        <div className="page">
          <ApiKeySetup
            host={host}
            runtimeActive={runtime.state.connection === "open" ? runtime.state.apiKeyConfigured : null}
            onRestartRuntime={restartRuntime}
            onDone={(status) => {
              refreshCatalog();
              // A failed runtime hand-over stays on this screen so the user sees why.
              if (status.runtime !== "failed") setRoute("model");
            }}
            onSkip={() => setRoute("model")}
          />
        </div>
      )}
      {route === "model" && (
        <div className="page">
          <ModelSelection
            providers={runtime.state.catalog}
            selected={prefs.model}
            runtimeAvailable={runtime.state.connection === "open"}
            issue={issue}
            onAddKey={() => setRoute("apiKey")}
            onRefresh={refreshCatalog}
            onSelect={(choice) => {
              updatePrefs({ model: choice, onboardingCompleted: true });
              setRoute("live");
            }}
          />
        </div>
      )}
      {route === "live" && (
        <LiveSession runtime={runtime} model={prefs.model} onOpenSettings={() => setRoute("settings")} />
      )}
      {route === "settings" && (
        <Settings
          host={host}
          runtime={runtime}
          theme={prefs.theme}
          onTheme={(theme) => updatePrefs({ theme })}
          onChangeModel={() => setRoute("model")}
          model={prefs.model}
          modelIssue={issue}
          onRestartRuntime={restartRuntime}
          onEmotionMode={(mode) => updatePrefs({ emotionMode: mode })}
        />
      )}
    </div>
  );
}
