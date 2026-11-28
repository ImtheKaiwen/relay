import { tr } from "../../shared/i18n/tr";
import type { EmotionConsentValue } from "./mode";

interface SwitchProps {
  value: EmotionConsentValue;
  onChange: (value: EmotionConsentValue) => void;
  disabled?: boolean;
}

/** Two independent permissions, both off until the user turns them on (05 §8.1, 04 §11.1). */
export function EmotionSwitches({ value, onChange, disabled = false }: SwitchProps) {
  return (
    <>
      <label className="row option">
        <input
          type="checkbox"
          role="switch"
          checked={value.localAnalysis}
          disabled={disabled}
          onChange={(e) => {
            onChange({ localAnalysis: e.target.checked, share: e.target.checked && value.share });
          }}
        />
        <span>{tr.onboarding.emotionLocal}</span>
      </label>
      <label className={value.localAnalysis ? "row option" : "row option option-off"}>
        <input
          type="checkbox"
          role="switch"
          checked={value.localAnalysis && value.share}
          disabled={disabled || !value.localAnalysis}
          aria-describedby="emotion-share-note"
          onChange={(e) => {
            onChange({ localAnalysis: value.localAnalysis, share: e.target.checked });
          }}
        />
        <span className={value.localAnalysis ? undefined : "muted"}>{tr.onboarding.emotionShare}</span>
      </label>
      <p id="emotion-share-note" className="caption">
        {tr.onboarding.emotionShareNote}
      </p>
      <p className="caption">{tr.onboarding.emotionPolicyNote}</p>
    </>
  );
}

export function EmotionConsent({ value, onChange, headingId }: SwitchProps & { headingId?: string }) {
  return (
    <div className="onboarding-body">
      <h1 id={headingId}>{tr.onboarding.emotionTitle}</h1>
      <p className="onboarding-lead">{tr.onboarding.emotionBody}</p>
      <EmotionSwitches value={value} onChange={onChange} />
      <p className="caption">{tr.onboarding.emotionLater}</p>
    </div>
  );
}
