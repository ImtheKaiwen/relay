import { useState } from "react";
import type { RuntimeController } from "../../app/useRuntime";
import type { EmotionModeName } from "../../shared/api/contracts";
import type { DesktopHostClient } from "../../shared/api/hostClient";
import { errorText, tr } from "../../shared/i18n/tr";
import type { ThemePreference } from "../../shared/state/preferences";
import { ApiKeySetup } from "../credentials/ApiKeySetup";
import { AudioDevices } from "./AudioDevices";
import { EmotionModelConfig } from "./EmotionModelConfig";

export const EMOTION_CONSENT_VERSION = "emotion-consent-v1";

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
    <div className="page">
      <div className="stack narrow">
        <h1>{tr.settings.title}</h1>

        <section className="card stack" aria-labelledby="s-appearance">
          <h2 id="s-appearance">{tr.settings.appearance}</h2>
          <div className="row" role="radiogroup" aria-labelledby="s-appearance">
            {(["light", "dark", "system"] as const).map((option) => (
              <label key={option} className="row">
                <input
                  type="radio"
                  name="theme"
                  checked={theme === option}
                  onChange={() => {
                    onTheme(option);
                  }}
                />
                {tr.settings.theme[option]}
              </label>
            ))}
          </div>
        </section>

        <section className="card stack" aria-labelledby="s-openai">
          <h2 id="s-openai">{tr.settings.openai}</h2>
          <ApiKeySetup
            host={host}
            compact
            runtimeActive={state.connection === "open" ? state.apiKeyConfigured : null}
            onRestartRuntime={onRestartRuntime}
            onDone={() => {
              runtime.refreshCatalog();
            }}
          />
          <p data-testid="current-model">
            {tr.models.current}: {model ? <code>{model.modelId}</code> : "—"}
          </p>
          {modelIssue && (
            <p className="alert-error" role="alert">
              {tr.models.selectionInvalid}: {tr.models.unavailable[modelIssue] ?? modelIssue}
            </p>
          )}
          <div>
            <button type="button" className="btn" onClick={onChangeModel}>
              {tr.models.title}
            </button>
          </div>
        </section>

        <AudioDevices liveMicrophone={liveMicrophone} />

        <section className="card stack" aria-labelledby="s-emotion">
          <h2 id="s-emotion">{tr.settings.emotion}</h2>
          <div className="stack" role="radiogroup" aria-labelledby="s-emotion">
            {(["off", "visual_only", "adaptive"] as const).map((option) => (
              <label key={option} className="row">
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
          <p className="caption">
            Model: {state.emotionStatus?.model_state ?? "—"}
            {state.emotionStatus?.reason ? ` (${state.emotionStatus.reason})` : ""}
          </p>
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

        <section className="card stack" aria-labelledby="s-privacy">
          <h2 id="s-privacy">{tr.settings.privacy}</h2>
          <p>{tr.settings.privacyBody}</p>
        </section>

        <section className="card stack" aria-labelledby="s-diag">
          <h2 id="s-diag">{tr.settings.diagnostics}</h2>
          <p>
            {tr.settings.runtime}: {runtimeStatus?.state ?? "—"} · WS: {state.connection}
            {runtimeStatus ? ` · restarts: ${runtimeStatus.restarts}` : ""}
          </p>
          <div>
            <button type="button" className="btn" onClick={() => void restart()} disabled={host.kind === "mock"}>
              {tr.settings.restart}
            </button>
          </div>
        </section>

        <section className="card stack" aria-labelledby="s-about">
          <h2 id="s-about">{tr.settings.about}</h2>
          <p className="caption">{tr.settings.aboutBody}</p>
        </section>
      </div>
    </div>
  );
}
