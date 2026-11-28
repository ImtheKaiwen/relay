import { Dialog, DialogContent, DialogTitle } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import { LiveTestConsent } from "./LiveTestConsent";
import type { ComponentProps } from "react";

/**
 * The paid-session consent in its own layer, so it is never squeezed into the vehicle stage.
 * The card and its rules (cost, duration limit, explicit acknowledgement) are unchanged; closing
 * the window starts nothing. This is not the tool approval card.
 */
export function LiveTestDialog({
  open,
  onOpenChange,
  onStart,
  ...consent
}: ComponentProps<typeof LiveTestConsent> & {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent closeLabel={tr.liveTest.close} aria-describedby={undefined} className="live-consent-dialog">
        <DialogTitle className="sr-only">{tr.liveTest.title}</DialogTitle>
        <LiveTestConsent
          {...consent}
          onStart={(value) => {
            onOpenChange(false);
            onStart(value);
          }}
        />
      </DialogContent>
    </Dialog>
  );
}
