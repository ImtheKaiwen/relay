import { AppHeader, Button, type StatusTone, type ThemePreference, Toaster } from "@relay/ui";
import { LayoutDashboard, Mic, Radio } from "lucide-react";
import { useEffect } from "react";
import { ApiKeySetup } from "../features/credentials/ApiKeySetup";
import { ModelSelection } from "../features/models/ModelSelection";
import { Recovery } from "../features/recovery/Recovery";
import { Settings } from "../features/settings/Settings";
import { LiveSessionView } from "../features/voice/LiveSessionView";
import { useVoiceSession } from "../features/voice/useVoiceSession";
import type { DesktopHostClient } from "../shared/api/hostClient";
import { modelLabel } from "../shared/format";
import { tr } from "../shared/i18n/tr";
import type { Preferences } from "../shared/state/preferences";
import { selectionIssue } from "../shared/state/selection";
import type { RuntimeController } from "./useRuntime";

export type ShellRoute = "apiKey" | "model" | "live" | "settings";

interface Props {
  host: DesktopHostClient;
  runtime: RuntimeController;
  prefs: Preferences;
  updatePrefs: (patch: Partial<Preferences>) => void;
  route: ShellRoute;
  setRoute: (route: ShellRoute) => void;
}

const CONNECTION: Record<string, { tone: StatusTone; label: string }> = {
  open: { tone: "ok", label: "Bağlı" },
  connecting: { tone: "neutral", label: "Bağlanıyor" },
  disconnected: { tone: "neutral", label: "Bağlı değil" },
  unavailable: { tone: "error", label: "Bağlantı yok" },
  auth_failed: { tone: "error", label: "Yerel doğrulama başarısız" },
};

/**
 * The application frame. The voice session (one microphone capture, one playback) lives HERE,
 * above the screens, so opening Settings or switching theme never stops the conversation; the
 * header says when audio is live elsewhere.
 */
export function Shell({ host, runtime, prefs, updatePrefs, route, setRoute }: Props) {
  const session = useVoiceSession(runtime, prefs.model);
  const { refreshCatalog } = runtime;
  const catalogReady = runtime.state.connection === "open" && runtime.state.catalog.length > 0;
  const issue = selectionIssue(prefs.model, runtime.state.catalog, catalogReady);
  const { applyOutputDevice } = session;

  // Entering the model screen always asks for a fresh catalog (the key may have changed).
  useEffect(() => {
    if (route === "model" || route === "settings") refreshCatalog();
    if (route === "live") applyOutputDevice();
  }, [route, refreshCatalog, applyOutputDevice]);

  const restartRuntime = () => {
    void host.restartRuntime().catch(() => undefined);
    runtime.reconnect();
  };
  const runtimeDown = runtime.state.connection === "unavailable" || runtime.state.connection === "auth_failed";
  const theme: ThemePreference = prefs.theme;
  const elsewhere = route !== "live" && (session.micOn || session.sessionActive);
  const modelId = session.activeModel?.modelId ?? null;

  return (
    <div className="app-shell">
      {host.kind === "mock" && (
        <div className="banner" role="note">
          {tr.mock.banner}
        </div>
      )}
      <AppHeader
        model={modelId ? modelLabel(modelId) : null}
        modelId={modelId}
        notice={<Toaster label="Bildirim" closeLabel="Bildirimi kapat" />}
        onModel={() => {
          setRoute("model");
        }}
        connection={CONNECTION[runtime.state.connection] ?? { tone: "neutral", label: runtime.state.connection }}
        theme={theme}
        onTheme={(next) => {
          updatePrefs({ theme: next });
        }}
        onSettings={() => {
          setRoute("settings");
        }}
        indicator={
          elsewhere ? (
            <Button variant="default" size="lg" onClick={() => { setRoute("live"); }}>
              {session.micOn ? <Mic aria-hidden="true" /> : <Radio aria-hidden="true" />}
              {session.micOn ? tr.live.micOnElsewhere : tr.live.sessionElsewhere}
            </Button>
          ) : undefined
        }
        nav={
          route !== "live" && prefs.model ? (
            <Button variant="outline" size="lg" onClick={() => { setRoute("live"); }}>
              <LayoutDashboard aria-hidden="true" />
              Canlı
            </Button>
          ) : undefined
        }
      />
      {runtimeDown && route !== "settings" && (
        <div className="page page-slim">
          <Recovery
            authFailed={runtime.state.connection === "auth_failed"}
            lastErrorCode={runtime.runtimeStatus?.last_error_code ?? null}
            onRetry={restartRuntime}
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
            onSkip={() => {
              setRoute("model");
            }}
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
            onAddKey={() => {
              setRoute("apiKey");
            }}
            onRefresh={refreshCatalog}
            onSelect={(choice) => {
              updatePrefs({ model: choice, onboardingCompleted: true });
              setRoute("live");
            }}
          />
        </div>
      )}
      {route === "live" && (
        <LiveSessionView
          session={session}
          model={prefs.model}
          connectionOpen={runtime.state.connection === "open"}
          onOpenSettings={() => {
            setRoute("settings");
          }}
        />
      )}
      {route === "settings" && (
        <Settings
          host={host}
          runtime={runtime}
          theme={theme}
          onTheme={(next) => {
            updatePrefs({ theme: next });
          }}
          onChangeModel={() => {
            setRoute("model");
          }}
          model={prefs.model}
          modelIssue={issue}
          onRestartRuntime={restartRuntime}
          onEmotionMode={(mode) => {
            updatePrefs({ emotionMode: mode });
          }}
          liveMicrophone={session.micOn}
        />
      )}
    </div>
  );
}
