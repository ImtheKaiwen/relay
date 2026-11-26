import { AudioLines } from "lucide-react";
import type { EmotionObservation, EmotionStatus } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

interface Props {
  status: EmotionStatus | null;
  observation: EmotionObservation | null;
  /** Opens Settings (Yerel duygu modeli) when the model cannot be used. */
  onOpenSettings?: (() => void) | undefined;
}

/**
 * "Tahmini ses tonu" indicator (05 §8.2). Uncalibrated scores are never shown,
 * labels are shown only as the model's own identifiers, and the TEST adapter is
 * always visibly marked as not being an emotion model.
 */
export function EmotionIndicator({ status, observation, onOpenSettings }: Props) {
  let text: string;
  if (!status || status.mode === "off") text = tr.emotion.off;
  else if (status.model_state === "loading") text = tr.emotion.loading;
  else if (status.model_state === "unavailable")
    text = (status.reason && tr.emotion.unavailableReasons[status.reason]) || tr.emotion.unavailable;
  else if (status.model_state === "degraded") text = tr.emotion.degraded;
  else if (status.model_state === "error") text = tr.emotion.error;
  else if (!observation) text = tr.emotion.waiting;
  else if (observation.quality === "silence") text = tr.emotion.noSpeech;
  else if (observation.quality === "out_of_domain") text = tr.emotion.nonSpeech;
  else if (observation.uncertain || observation.label === null) text = tr.emotion.uncertain;
  else text = `${tr.emotion.title}: ${tr.emotion.labels[observation.label] ?? observation.label}`;

  const isTest = status?.source === "test_fake_adapter";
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
      {status?.mode !== "off" && status?.model_state === "unavailable" && onOpenSettings && (
        <div>
          <button type="button" className="btn" onClick={onOpenSettings}>
            {tr.emotion.openSettings}
          </button>
        </div>
      )}
      {status?.mode === "visual_only" && status.model_state === "ready" && (
        <p className="caption">{tr.emotion.estimateNote}</p>
      )}
      {status?.mode === "adaptive" && <p className="caption">{tr.emotion.adaptiveNote}</p>}
    </section>
  );
}
