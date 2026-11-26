import { ListChecks, Mic, ShieldCheck, Waypoints } from "lucide-react";
import { useState } from "react";
import { tr } from "../../shared/i18n/tr";
import { EmotionConsent, type EmotionConsentValue } from "../emotion/EmotionConsent";

interface Props {
  onFinish: (consent: EmotionConsentValue) => void;
}

const STEP_ICONS = [Mic, ListChecks, Waypoints, ShieldCheck] as const;

const INTRO = [
  { title: tr.onboarding.welcomeTitle, body: tr.onboarding.welcomeBody },
  { title: tr.onboarding.capabilitiesTitle, body: tr.onboarding.capabilitiesBody },
  { title: tr.onboarding.technologyTitle, body: tr.onboarding.technologyBody },
] as const;

/** Welcome -> capabilities -> technology -> emotion consent (S1, S1.5). */
export function Onboarding({ onFinish }: Props) {
  const [step, setStep] = useState(0);
  const [consent, setConsent] = useState<EmotionConsentValue>({ localAnalysis: false });
  const total = INTRO.length + 1;
  const intro = INTRO[step];
  const Icon = STEP_ICONS[step] ?? Mic;

  return (
    <main className="onboarding">
      <section key={step} className="stack onboarding-card" aria-labelledby="onboarding-title">
        <span className="onboarding-icon">
          <Icon aria-hidden="true" />
        </span>
        {intro ? (
          <>
            <h1 id="onboarding-title">{intro.title}</h1>
            <p>{intro.body}</p>
          </>
        ) : (
          <EmotionConsent value={consent} onChange={setConsent} headingId="onboarding-title" />
        )}
        <div className="dots" aria-label={`${step + 1} / ${total}`}>
          {Array.from({ length: total }, (_, i) => (
            <span key={i} className="dot" aria-current={i === step ? "step" : undefined} />
          ))}
        </div>
        <div className="row">
          <button
            type="button"
            className="btn"
            disabled={step === 0}
            onClick={() => {
              setStep((s) => Math.max(0, s - 1));
            }}
          >
            {tr.common.back}
          </button>
          {intro ? (
            <>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setStep((s) => s + 1);
                }}
              >
                {tr.common.next}
              </button>
              {/* Skip only skips intro slides; emotion consent stays OFF (05 §8.1). */}
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  onFinish({ localAnalysis: false });
                }}
              >
                {tr.common.skip}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                onFinish(consent);
              }}
            >
              {tr.onboarding.finish}
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
