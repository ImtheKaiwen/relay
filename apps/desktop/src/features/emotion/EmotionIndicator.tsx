import type { EmotionObservation, EmotionStatus } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

interface Props {
  status: EmotionStatus | null;
  observation: EmotionObservation | null;
}

/**
 * "Tahmini ses tonu" indicator (05 §8.2). Uncalibrated scores are never shown,
 * labels are shown only as the model's own identifiers, and the TEST adapter is
 * always visibly marked as not being an emotion model.
 */
export function EmotionIndicator({ status, observation }: Props) {
  let text: string;
  if (!status || status.mode === "off") text = tr.emotion.off;
  else if (status.model_state === "loading") text = tr.emotion.loading;
  else if (status.model_state === "unavailable") text = tr.emotion.unavailable;
  else if (status.model_state === "degraded") text = tr.emotion.degraded;
  else if (status.model_state === "error") text = tr.emotion.error;
  else if (!observation) text = tr.emotion.waiting;
  else if (observation.uncertain || observation.label === null) text = tr.emotion.uncertain;
  else text = `${tr.emotion.title}: ${observation.label}`;

  const isTest = status?.source === "test_fake_adapter";
  return (
    <section className="card stack" aria-label={tr.emotion.title}>
      <div className="row">
        <strong>{tr.emotion.title}</strong>
        {isTest && <span className="badge badge-warning">{tr.emotion.testAdapter}</span>}
      </div>
      <p aria-live="polite" style={{ margin: 0 }}>
        {text}
      </p>
      {status?.mode === "adaptive" && <p className="caption">{tr.emotion.adaptiveNote}</p>}
    </section>
  );
}
