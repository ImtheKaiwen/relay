import { Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import type { RuntimeController } from "../../app/useRuntime";
import type { EmotionModeName } from "../../shared/api/contracts";
import type { DesktopHostClient } from "../../shared/api/hostClient";
import { modelLabel } from "../../shared/format";
import { errorText, tr } from "../../shared/i18n/tr";
import type { ThemePreference } from "../../shared/state/preferences";
import { ApiKeySetup } from "../credentials/ApiKeySetup";
import { AudioDevices } from "./AudioDevices";
import { EmotionModelConfig } from "./EmotionModelConfig";
import { EmotionSwitches } from "../emotion/EmotionConsent";
import { consentFor, modeFor, setModePayload } from "../emotion/mode";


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
  onEmotionMode: (mode: EmotionModeName) => void;
  /** The running session holds the microphone. */
  liveMicrophone?: boolean;
}

/** Smooth only for people who have not asked for less motion. */
function smooth(): ScrollBehavior {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: no-preference)").matches
    ? "smooth"
    : "auto";
}

/** The group the reader is looking at, for the segmented control. Display only. */
function useSectionInView() {
  const [section, setSection] = useState<string>(GROUPS[0][0]);
  useEffect(() => {
    const onScroll = (event: Event) => {
      const box = event.target;
      if (!(box instanceof HTMLElement) || !box.querySelector(".settings")) return;
      const top = box.getBoundingClientRect().top;
      const atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 4;
      let current: string = GROUPS[0][0];
      for (const [id] of GROUPS) {
        const group = document.getElementById(id);
        if (group && (atEnd || group.getBoundingClientRect().top - top <= 96)) current = id;
      }
      setSection(current);
    };
    document.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("scroll", onScroll, true);
    };
  }, []);
  return [section, setSection] as const;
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
  const [section, setSection] = useSectionInView();
  const mode = state.emotionStatus?.mode ?? "off";

  const setMode = async (next: EmotionModeName) => {
    setEmotionError(null);
    const client = getClient();
    if (!client) {
      setEmotionError("RUNTIME_UNAVAILABLE");
      return;
    }
    const result = await client
      .request("emotion.set_mode", setModePayload(next))
      .catch(() => null);
    if (!result) setEmotionError("RUNTIME_UNAVAILABLE");
    else if (!result.ok) setEmotionError(result.error_code ?? "default");
    else onEmotionMode(next);
  };

  // "Onar / Yeniden dene": stop the engine and start it again in the user's current mode.
  const repairEmotion = async () => {
    const client = getClient();
    const current = state.emotionStatus?.mode ?? "off";
    if (!client || current === "off") return;
    const request = (mode: EmotionModeName) => client.request("emotion.set_mode", setModePayload(mode));
    await request("off").catch(() => null);
    await request(current).catch(() => null);
  };

  const restart = async () => {
    await host.restartRuntime().catch(() => undefined);
    reconnect();
  };

  return (
    <div className="settings">
      <nav className="settings-nav" aria-label="Ayar bölümleri">
        <ul>
          {GROUPS.map(([id, label]) => (
            <li key={id}>
              <button
                type="button"
                className="settings-tab"
                aria-current={section === id ? "true" : undefined}
                onClick={() => {
                  setSection(id);
                  document.getElementById(id)?.scrollIntoView({ block: "start", behavior: smooth() });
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
          {host.kind === "web" ? (
            <section className="card stack" aria-label={tr.apiKey.title}>
              <p>{tr.web.keyNote}</p>
              <div>
                <button type="button" className="btn" onClick={() => host.signOut?.()}>
                  {tr.web.signOut}
                </button>
              </div>
            </section>
          ) : (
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
          )}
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
            <div className="stack" role="group" aria-labelledby="s-emotion">
              <EmotionSwitches
                value={consentFor(mode)}
                disabled={state.connection !== "open" || state.emotionStatus?.adaptive_available === false}
                onChange={(value) => void setMode(modeFor(value))}
              />
            </div>
            {state.emotionStatus?.adaptive_available === false && (
              <p className="note">{tr.onboarding.emotionPolicyOff}</p>
            )}
            {emotionError && (
              <p className="alert-error" role="alert">
                {errorText(emotionError)}
              </p>
            )}
          </section>
          {host.kind !== "web" && (
            <EmotionModelConfig
              host={host}
              status={state.emotionStatus}
              onApplied={() => {
                reconnect();
              }}
              onRepair={repairEmotion}
            />
          )}
        </div>

        <div className="settings-group" id="g-diagnostics">
          <h2 id="s-diag">{tr.settings.diagnostics}</h2>
          <section className="card setting-line" aria-labelledby="s-diag">
            <p className="caption">
              {tr.settings.runtime}: {tr.settings.runtimeStates[runtimeStatus?.state ?? ""] ?? runtimeStatus?.state ?? "—"} ·{" "}
              {tr.settings.link}: {tr.settings.linkStates[state.connection] ?? state.connection}
              {runtimeStatus ? ` · ${tr.settings.restarts}: ${String(runtimeStatus.restarts)}` : ""}
            </p>
            <button type="button" className="btn" onClick={() => void restart()} disabled={host.kind !== "tauri"}>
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
