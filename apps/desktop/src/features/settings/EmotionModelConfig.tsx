import { useEffect, useRef, useState } from "react";
import type { EmotionStatus } from "../../shared/api/contracts";
import { type DesktopHostClient, type EmotionConfigView, HostError } from "../../shared/api/hostClient";
import { tr } from "../../shared/i18n/tr";

interface Props {
  host: DesktopHostClient;
  status: EmotionStatus | null;
  /** Called after the runtime was restarted with a developer-chosen model. */
  onApplied: () => void;
  /** Re-run the model start (off, then the current mode again). */
  onRepair: () => Promise<void>;
}

const STATE_LABEL: Record<string, string> = {
  ready: tr.emotionModel.stateReady,
  loading: tr.emotionModel.stateLoading,
  off: tr.emotionModel.stateOff,
  unavailable: tr.emotionModel.stateUnavailable,
  degraded: tr.emotionModel.stateUnavailable,
  error: tr.emotionModel.stateUnavailable,
};

/**
 * "Duygu analizi": status only for normal users - the model ships with the installer and is found,
 * verified and started automatically. The external model folder / interpreter pickers exist only in
 * developer mode (debug build or RELAY_DEVELOPER_UI=1) and are never shown to end users.
 */
export function EmotionModelConfig({ host, status, onApplied, onRepair }: Props) {
  const [view, setView] = useState<EmotionConfigView | null>(null);
  const [modelDir, setModelDir] = useState<string | null>(null);
  const [python, setPython] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const touched = useRef(false); // an unsaved pick must not be overwritten by a refresh

  // Load on mount and whenever the runtime's emotion state changes (restart, mode switch).
  const modelState = status?.model_state;
  useEffect(() => {
    let alive = true;
    host
      .emotionConfig()
      .then((value) => {
        if (!alive) return;
        setView(value);
        if (!touched.current) {
          setModelDir(value.model_dir);
          setPython(value.python);
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [host, modelState]);

  const fail = (caught: unknown) => {
    setError(caught instanceof HostError ? caught.code : "EMOTION_PICKER_FAILED");
  };

  const pick = async (kind: "dir" | "python") => {
    setError(null);
    setDone(false);
    try {
      const chosen = kind === "dir" ? await host.pickEmotionModelDir() : await host.pickEmotionPython();
      if (chosen === null) return; // dialog cancelled
      touched.current = true;
      if (kind === "dir") setModelDir(chosen);
      else setPython(chosen);
    } catch (caught) {
      fail(caught);
    }
  };

  const apply = async (nextModel: string | null, nextPython: string | null) => {
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      const saved = await host.saveEmotionConfig(nextModel, nextPython);
      touched.current = false;
      setView(saved);
      setModelDir(saved.model_dir);
      setPython(saved.python);
      setDone(true);
      onApplied();
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(false);
    }
  };

  const repair = async () => {
    setBusy(true);
    setError(null);
    try {
      await onRepair();
    } finally {
      setBusy(false);
    }
  };

  const state = status?.model_state ?? "off";
  const reason = status?.reason ?? null;
  const reasonText = reason ? (tr.emotion.unavailableReasons[reason] ?? reason) : null;
  const dirty = view !== null && (modelDir !== view.model_dir || python !== view.python);
  const failing = state === "unavailable" || state === "error" || state === "degraded";
  const modeOn = status !== null && status.mode !== "off";

  return (
    <section className="card stack" aria-labelledby="s-emotion-model">
      <h2 id="s-emotion-model">{tr.emotionModel.title}</h2>
      <p className="caption">{tr.emotionModel.intro}</p>

      <p data-testid="emotion-model-status">
        {tr.emotionModel.status}: <strong>{STATE_LABEL[state] ?? state}</strong>
        {reasonText && failing ? ` — ${reasonText}` : ""}
      </p>
      {view && (
        <p className="caption" data-testid="emotion-model-presence">
          {view.bundled ? tr.emotionModel.bundled : tr.emotionModel.notBundled}
        </p>
      )}
      {modeOn && failing && (
        <div>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void repair()}>
            {tr.emotionModel.repair}
          </button>
        </div>
      )}

      {view?.developer_mode && (
        <details className="stack" data-testid="emotion-dev-block">
          <summary>{tr.emotionModel.developerTitle}</summary>
          <p className="caption">{tr.emotionModel.developerNote}</p>

          <div className="stack">
            <strong>{tr.emotionModel.modelDir}</strong>
            <code data-testid="emotion-model-dir">
              {modelDir ?? view.effective_model_dir ?? tr.emotionModel.notSet}
            </code>
            <div className="row">
              <button type="button" className="btn" disabled={busy} onClick={() => void pick("dir")}>
                {tr.emotionModel.pickDir}
              </button>
            </div>
          </div>

          <div className="stack">
            <strong>{tr.emotionModel.python}</strong>
            <code data-testid="emotion-python">{python ?? tr.emotionModel.notSet}</code>
            <div className="row">
              <button type="button" className="btn" disabled={busy} onClick={() => void pick("python")}>
                {tr.emotionModel.pickPython}
              </button>
            </div>
            <p className="caption">{tr.emotionModel.pythonNote}</p>
          </div>

          <p className="caption">{tr.emotionModel.source[view.source]}</p>

          <div className="row">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy || !dirty}
              onClick={() => void apply(modelDir, python)}
            >
              {busy ? tr.emotionModel.saving : tr.emotionModel.save}
            </button>
            {(view.model_dir || view.python) && (
              <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void apply(null, null)}>
                {tr.emotionModel.clear}
              </button>
            )}
          </div>
          {done && !error && <p role="status">{tr.emotionModel.saved}</p>}
        </details>
      )}

      {error && (
        <p className="alert-error" role="alert">
          {tr.emotionModel.errors[error] ?? error}
        </p>
      )}
    </section>
  );
}
