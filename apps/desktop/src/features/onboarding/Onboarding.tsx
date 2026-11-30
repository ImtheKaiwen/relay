import { BrandTile, Button } from "@relay/ui";
import { ListChecks, Mic, ShieldCheck, Waypoints } from "lucide-react";
import { useState } from "react";
import { tr } from "../../shared/i18n/tr";
import { EmotionConsent } from "../emotion/EmotionConsent";
import type { EmotionConsentValue } from "../emotion/mode";

interface Props {
  /** null: the consent step was skipped, so it is still to be asked. */
  onFinish: (consent: EmotionConsentValue | null) => void;
  /** False when this installation does not offer emotion analysis: no consent step. */
  offerEmotion?: boolean;
}

const STEP_ICONS = [Mic, ListChecks, Waypoints, ShieldCheck] as const;

const INTRO = [
  { title: tr.onboarding.welcomeTitle, body: tr.onboarding.welcomeBody },
  { title: tr.onboarding.capabilitiesTitle, body: tr.onboarding.capabilitiesBody },
  { title: tr.onboarding.technologyTitle, body: tr.onboarding.technologyBody },
] as const;

/** Welcome -> capabilities -> technology -> emotion consent (S1, S1.5). */
export function Onboarding({ onFinish, offerEmotion = true }: Props) {
  const [step, setStep] = useState(0);
  const [consent, setConsent] = useState<EmotionConsentValue>({ localAnalysis: false, share: false });
  const total = INTRO.length + (offerEmotion ? 1 : 0);
  const last = step === total - 1;
  const intro = INTRO[step];
  const Icon = STEP_ICONS[step] ?? Mic;

  return (
    <main className="onboarding">
      <div className="onboarding-brand" aria-hidden="true">
        <BrandTile />
        <span>Relay</span>
      </div>
      <section key={step} className="onboarding-card" aria-labelledby="onboarding-title">
        <span className="onboarding-icon">
          <Icon aria-hidden="true" />
        </span>
        {intro ? (
          <div className="onboarding-body">
            <h1 id="onboarding-title">{intro.title}</h1>
            <p className="onboarding-lead">{intro.body}</p>
          </div>
        ) : (
          <EmotionConsent value={consent} onChange={setConsent} headingId="onboarding-title" />
        )}
        <div className="onboarding-footer">
          <div className="dots" aria-label={`${step + 1} / ${total}`}>
            {Array.from({ length: total }, (_, i) => (
              <span key={i} className="dot" aria-current={i === step ? "step" : undefined} />
            ))}
          </div>
          <div className="row onboarding-actions">
            {/* Skip leaves the permissions off; they are asked once later (05 §8.1). */}
            {intro && (
              <Button
                variant="ghost"
                size="lg"
                onClick={() => {
                  onFinish(null);
                }}
              >
                {tr.common.skip}
              </Button>
            )}
            <Button
              variant="outline"
              size="lg"
              disabled={step === 0}
              onClick={() => {
                setStep((s) => Math.max(0, s - 1));
              }}
            >
              {tr.common.back}
            </Button>
            <Button
              size="lg"
              className="onboarding-next"
              onClick={() => {
                if (!last) setStep((s) => s + 1);
                else onFinish(offerEmotion ? consent : null);
              }}
            >
              {last ? tr.onboarding.finish : tr.common.next}
            </Button>
          </div>
        </div>
      </section>
    </main>
  );
}
