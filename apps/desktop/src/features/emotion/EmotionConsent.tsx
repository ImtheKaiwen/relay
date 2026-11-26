import { tr } from "../../shared/i18n/tr";

export interface EmotionConsentValue {
  localAnalysis: boolean;
}

interface Props {
  value: EmotionConsentValue;
  onChange: (value: EmotionConsentValue) => void;
  headingId?: string;
}

/**
 * Two independent switches, both OFF by default (05 §8.1, 04 §11.1). The second
 * (sharing with OpenAI) is disabled: no verified provider context capability and
 * no verified model exist, so it cannot be granted in this build.
 */
export function EmotionConsent({ value, onChange, headingId }: Props) {
  return (
    <div className="onboarding-body">
      <h1 id={headingId}>{tr.onboarding.emotionTitle}</h1>
      <p className="onboarding-lead">{tr.onboarding.emotionBody}</p>
      <label className="row option">
        <input
          type="checkbox"
          role="switch"
          checked={value.localAnalysis}
          onChange={(e) => {
            onChange({ localAnalysis: e.target.checked });
          }}
        />
        <span>{tr.onboarding.emotionLocal}</span>
      </label>
      <label className="row option option-off" aria-disabled="true">
        <input type="checkbox" role="switch" checked={false} disabled aria-describedby="emotion-share-reason" />
        <span className="muted">{tr.onboarding.emotionShare}</span>
      </label>
      <p id="emotion-share-reason" className="caption">
        {tr.onboarding.emotionShareBlocked}
      </p>
      <p className="caption">{tr.onboarding.emotionModelMissing}</p>
      <p className="caption">{tr.onboarding.emotionLater}</p>
    </div>
  );
}
