import { Button, Dialog, DialogContent, DialogTitle } from "@relay/ui";
import { useState } from "react";
import { tr } from "../../shared/i18n/tr";
import { EmotionSwitches } from "./EmotionConsent";
import type { EmotionConsentValue } from "./mode";

/**
 * Asked once, for people who never answered the current consent text. Closing it keeps what was
 * already chosen and grants nothing new.
 */
export function EmotionAskDialog({
  initial,
  onAnswer,
}: {
  initial: EmotionConsentValue;
  onAnswer: (value: EmotionConsentValue) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onAnswer(initial);
      }}
    >
      <DialogContent closeLabel={tr.emotion.askClose} aria-describedby={undefined} className="live-consent-dialog">
        <DialogTitle>{tr.onboarding.emotionTitle}</DialogTitle>
        <div className="stack">
          <p>{tr.onboarding.emotionBody}</p>
          <EmotionSwitches value={value} onChange={setValue} />
          <p className="caption">{tr.onboarding.emotionLater}</p>
          <div>
            <Button
              onClick={() => {
                onAnswer(value);
              }}
            >
              {tr.emotion.askSave}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
