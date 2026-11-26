import { Monitor, Moon, Sun } from "lucide-react";
import { useState } from "react";
import type { RuntimeController } from "../../app/useRuntime";
import type { EmotionModeName } from "../../shared/api/contracts";
import type { DesktopHostClient } from "../../shared/api/hostClient";
import { modelLabel } from "../../shared/format";
import { errorText, tr } from "../../shared/i18n/tr";
import type { ThemePreference } from "../../shared/state/preferences";
import { ApiKeySetup } from "../credentials/ApiKeySetup";
import { AudioDevices } from "./AudioDevices";
import { EmotionModelConfig } from "./EmotionModelConfig";

export const EMOTION_CONSENT_VERSION = "emotion-consent-v1";

const THEME_ICON = { light: Sun, dark: Moon, system: Monitor } as const;

/** The settings groups, in page order. */
const GROUPS = [
  ["g-appearance", tr.settings.appearance],
  ["g-model", tr.settings.modelGroup],
  ["g-audio", tr.settings.audioGroup],
  ["g-privacy", tr.settings.emotion],
  ["g-diagnostics", tr.settings.diagnostics],
] as const;

interface Props {
  host: DesktopHostClient;
  runtime: RuntimeController;
  theme: ThemePreference;
  onTheme: (theme: ThemePreference) => void;
  onChangeModel: () => void;
  model: { providerId: string; modelId: string } | null;
  modelIssue: string | null;
  onRestartRuntime: () => void;
  /** Remember the last local-analysis choice so a restart can re-apply it. */
  onEmotionMode: (mode: "off" | "visual_only") => void;
  /** The running session holds the microphone. */
  liveMicrophone?: boolean;
}

/** S6 — appearance, OpenAI key, emotion/privacy, diagnostics, about. */
export function Settings({
  host,
  runtime,
  theme,
  onTheme,
  onChangeModel,
  model,
  modelIssue,
  onRestartRuntime,
  onEmotionMode,
  liveMicrophone = false,
}: Props) {
  const { state, getClient, runtimeStatus, reconnect } = runtime;
  const [emotionError, setEmotionError] = useState<string | null>(null);
  const mode = state.emotionStatus?.mode ?? "off";

  const setMode = async (next: EmotionModeName) => {
    setEmotionError(null);
    const client = getClient();
    if (!client) {
      setEmotionError("RUNTIME_UNAVAILABLE");
      return;
    }
    const result = await client
      .request("emotion.set_mode", {
        mode: next,
        consent_version: EMOTION_CONSENT_VERSION,
        local_analysis_consent: next !== "off",
        share_with_provider_consent: next === "adaptive",
      })
      .catch(() => null);
    if (!result) setEmotionError("RUNTIME_UNAVAILABLE");
    else if (!result.ok) setEmotionError(result.error_code ?? "default");
    else if (next !== "adaptive") onEmotionMode(next);
  };

  // "Onar / Yeniden dene": stop the engine and start it again in the user's current mode.
  const repairEmotion = async () => {
    const client = getClient();
    const current = state.emotionStatus?.mode ?? "off";
    if (!client || current === "off") return;
    const request = (mode: EmotionModeName) =>
      client.request("emotion.set_mode", {
        mode,
        consent_version: EMOTION_CONSENT_VERSION,
        local_analysis_consent: mode !== "off",
        share_with_provider_consent: false,
      });
    await request("off").catch(() => null);
    await request(current).catch(() => null);
  };

  const restart = async () => {
    await host.restartRuntime().catch(() => undefined);
    reconnect();
  };

  return (
    <div className="page settings">
      <nav className="settings-nav" aria-label={tr.settings.title}>
        <h1>{tr.settings.title}</h1>
        <ul>
          {GROUPS.map(([id, label]) => (
            <li key={id}>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  document.getElementById(id)?.scrollIntoView({ block: "start" });
                }}
              >
                {label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div className="settings-content">
        <div className="settings-group" id="g-appearance">
          <h2 id="s-appearance">{tr.settings.appearance}</h2>
          <section className="card stack" aria-labelledby="s-appearance">
            <div className="choices" role="radiogroup" aria-labelledby="s-appearance">
              {(["light", "dark", "system"] as const).map((option) => {
                const Icon = THEME_ICON[option];
                return (
                  <label key={option} className="choice">
                    <input
                      type="radio"
                      name="theme"
                      checked={theme === option}
                      onChange={() => {
                        onTheme(option);
                      }}
                    />
                    <Icon size={18} aria-hidden="true" />
                    <span>{tr.settings.theme[option]}</span>
                  </label>
                );
              })}
            </div>
          </section>
        </div>

        <div className="settings-group" id="g-model">
          <h2>{tr.settings.modelGroup}</h2>
          <section className="card setting-line" aria-label={tr.models.title}>
            <div>
              <p data-testid="current-model" className="setting-value">
                {tr.models.current}: {model ? <strong title={model.modelId}>{modelLabel(model.modelId)}</strong> : "—"}
              </p>
              {modelIssue && (
                <p className="alert-error" role="alert">
                  {tr.models.selectionInvalid}: {tr.models.unavailable[modelIssue] ?? modelIssue}
                </p>
              )}
            </div>
            <button type="button" className="btn" onClick={onChangeModel}>
              {tr.models.title}
            </button>
          </section>
          <div className="card">
            <ApiKeySetup
              host={host}
              compact
              runtimeActive={state.connection === "open" ? state.apiKeyConfigured : null}
              onRestartRuntime={onRestartRuntime}
              onDone={() => {
                runtime.refreshCatalog();
              }}
            />
          </div>
        </div>

        <div className="settings-group" id="g-audio">
          <h2>{tr.settings.audioGroup}</h2>
          <AudioDevices liveMicrophone={liveMicrophone} />
        </div>

        <div className="settings-group" id="g-privacy">
          <h2 id="s-emotion">{tr.settings.emotion}</h2>
          <section className="card stack" aria-labelledby="s-privacy">
            <h3 id="s-privacy">{tr.settings.privacy}</h3>
            <p>{tr.settings.privacyBody}</p>
          </section>
          <section className="card stack" aria-labelledby="s-emotion">
            <div className="stack" role="radiogroup" aria-labelledby="s-emotion">
              {(["off", "visual_only", "adaptive"] as const).map((option) => (
                <label key={option} className={option === "adaptive" ? "row option option-off" : "row option"}>
                  <input
                    type="radio"
                    name="emotion-mode"
                    checked={mode === option}
                    disabled={option === "adaptive" || state.connection !== "open"}
                    onChange={() => void setMode(option)}
                  />
                  <span className={option === "adaptive" ? "muted" : undefined}>
                    {tr.settings.emotionModes[option]}
                  </span>
                </label>
              ))}
            </div>
            <p className="caption">{tr.onboarding.emotionShareBlocked}</p>
            {emotionError && (
              <p className="alert-error" role="alert">
                {errorText(emotionError)}
              </p>
            )}
          </section>
          <EmotionModelConfig
            host={host}
            status={state.emotionStatus}
            onApplied={() => {
              reconnect();
            }}
            onRepair={repairEmotion}
          />
        </div>

        <div className="settings-group" id="g-diagnostics">
          <h2 id="s-diag">{tr.settings.diagnostics}</h2>
          <section className="card setting-line" aria-labelledby="s-diag">
            <p className="caption">
              {tr.settings.runtime}: {runtimeStatus?.state ?? "—"} · WS: {state.connection}
              {runtimeStatus ? ` · restarts: ${runtimeStatus.restarts}` : ""}
            </p>
            <button type="button" className="btn" onClick={() => void restart()} disabled={host.kind === "mock"}>
              {tr.settings.restart}
            </button>
          </section>
          <section className="card stack" aria-labelledby="s-about">
            <h3 id="s-about">{tr.settings.about}</h3>
            <p className="caption">{tr.settings.aboutBody}</p>
          </section>
        </div>
      </div>
    </div>
  );
}
