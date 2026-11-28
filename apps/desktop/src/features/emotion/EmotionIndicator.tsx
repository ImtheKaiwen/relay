import { AudioLines } from "lucide-react";
import { useEffect, useState } from "react";
import type { EmotionGuidance, EmotionObservation, EmotionStatus } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

interface Props {
  status: EmotionStatus | null;
  observation: EmotionObservation | null;
  /** The speaking-style note the runtime last sent in this session, if any. */
  guidance?: EmotionGuidance | null | undefined;
  /** A voice session is running, so audio is being analysed. */
  listening?: boolean | undefined;
  /** Loads the model again after a failure. */
  onRetry?: (() => void) | undefined;
  onOpenSettings?: (() => void) | undefined;
  /** One line for the voice dock instead of a card. */
  compact?: boolean;
}

/** An estimate older than its validity period is no longer shown. */
function useFresh(observation: EmotionObservation | null): EmotionObservation | null {
  const [expired, setExpired] = useState<EmotionObservation | null>(null);
  useEffect(() => {
    if (!observation) return;
    const timer = window.setTimeout(() => {
      setExpired(observation);
    }, observation.valid_for_ms);
    return () => {
      window.clearTimeout(timer);
    };
  }, [observation]);
  return observation === expired ? null : observation;
}

function describe(status: EmotionStatus | null, observation: EmotionObservation | null, listening: boolean): string {
  if (!status || status.mode === "off") return tr.emotion.off;
  if (status.model_state === "loading") return tr.emotion.loading;
  if (status.model_state === "unavailable")
    return (status.reason && tr.emotion.unavailableReasons[status.reason]) || tr.emotion.unavailable;
  if (status.model_state === "degraded") return tr.emotion.degraded;
  if (status.model_state === "error") return tr.emotion.error;
  if (!observation) return listening ? tr.emotion.analyzing : tr.emotion.ready;
  switch (observation.validity) {
    case "no_speech":
      return tr.emotion.noSpeech;
    case "not_speech":
      return tr.emotion.nonSpeech;
    case "low_confidence":
      return tr.emotion.lowConfidence;
    case "error":
      return tr.emotion.degraded;
    case "valid":
      return `${tr.emotion.title}: ${tr.emotion.labels[observation.emotion] ?? observation.emotion}`;
  }
}

/**
 * "Tahmini ses tonu" indicator (05 §8.2). Information only: it starts nothing and permits
 * nothing. Uncalibrated scores are never shown and the TEST adapter is always marked.
 */
export function EmotionIndicator({
  status,
  observation,
  guidance,
  listening = false,
  onRetry,
  onOpenSettings,
  compact = false,
}: Props) {
  const fresh = useFresh(observation);
  const on = status !== null && status.mode !== "off";
  const text = describe(status, fresh, listening);
  const isTest = status?.source === "test_fake_adapter";
  const failed = on && (status.model_state === "unavailable" || status.model_state === "error");
  const style =
    status?.mode === "adaptive" && guidance
      ? guidance.state === "applied"
        ? `${tr.emotion.styleApplied}: ${tr.emotion.tones[guidance.tone] ?? guidance.tone}`
        : guidance.state === "rejected"
          ? tr.emotion.styleRejected
          : tr.emotion.styleStandard
      : null;
  const actions = failed && (
    <>
      {onRetry && (
        <button type="button" className={compact ? "btn btn-ghost" : "btn"} onClick={onRetry}>
          {tr.emotion.retry}
        </button>
      )}
      {onOpenSettings && (
        <button type="button" className={compact ? "btn btn-ghost" : "btn"} onClick={onOpenSettings}>
          {tr.emotion.openSettings}
        </button>
      )}
    </>
  );

  if (compact) {
    return (
      <section className="emotion-line" aria-label={tr.emotion.title}>
        <AudioLines size={14} aria-hidden="true" />
        {isTest && <span className="badge badge-warning">{tr.emotion.testAdapter}</span>}
        <span aria-live="polite" title={on ? tr.emotion.estimateNote : undefined}>
          {text}
        </span>
        {style && <span className="muted">{style}</span>}
        {actions}
      </section>
    );
  }
  return (
    <section className="card emotion-card" aria-label={tr.emotion.title}>
      <div className="row">
        <AudioLines size={16} aria-hidden="true" />
        <strong>{tr.emotion.title}</strong>
        {isTest && <span className="badge badge-warning">{tr.emotion.testAdapter}</span>}
      </div>
      <p aria-live="polite" className="emotion-text">
        {text}
      </p>
      {style && <p className="caption">{style}</p>}
      {actions && <div className="row">{actions}</div>}
      {on && status.model_state === "ready" && <p className="caption">{tr.emotion.estimateNote}</p>}
      {status?.mode === "adaptive" && <p className="caption">{tr.emotion.adaptiveNote}</p>}
    </section>
  );
}
