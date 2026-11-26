import { ApprovalCardView } from "@relay/ui";
import { useEffect, useRef, useState } from "react";
import type { ApprovalRequested } from "../../shared/api/contracts";
import { formatWhen } from "../../shared/format";
import { errorText, tr } from "../../shared/i18n/tr";

export type ApprovalDecision = "approve" | "deny";

interface Props {
  approval: ApprovalRequested;
  onDecide: (approval: ApprovalRequested, decision: ApprovalDecision) => Promise<string | null>;
}

function secondsLeft(expiresAt: string): number {
  const ms = Date.parse(expiresAt) - Date.now();
  return Number.isFinite(ms) ? Math.max(0, Math.ceil(ms / 1000)) : 0;
}

/**
 * S5 — immutable approval card. Shows the full normalized target, one-time scope
 * and expiry. A click only *sends* a decision; the card disappears when the
 * runtime emits `approval.resolved` (no optimistic success) or the session ends.
 * There is no close button: ESC inside the card = deny, silence = expiry, and
 * neither ever runs the action.
 */
export function ApprovalCard({ approval, onDecide }: Props) {
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [remaining, setRemaining] = useState(() => secondsLeft(approval.expires_at));
  const denyRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    denyRef.current?.focus();
    const timer = setInterval(() => {
      setRemaining(secondsLeft(approval.expires_at));
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [approval.expires_at]);

  const decide = async (decision: ApprovalDecision) => {
    if (submitted) return;
    if (decision === "approve" && secondsLeft(approval.expires_at) === 0) return;
    setSubmitted(true);
    setError(null);
    const failure = await onDecide(approval, decision);
    if (failure) {
      setError(failure);
      setSubmitted(false);
    }
  };

  const title = typeof approval.target.title === "string" ? approval.target.title : null;
  const dueAt = typeof approval.target.due_at === "string" ? approval.target.due_at : null;
  const operation = tr.approval.actions[approval.action] ?? approval.action;
  const expired = remaining === 0;

  return (
    <ApprovalCardView
      titleId={`approval-${approval.approval_id}`}
      title={tr.approval.title}
      operation={operation}
      summary={title ?? operation}
      details={dueAt !== null ? <p className="approval-due">Tarih: {formatWhen(dueAt)}</p> : undefined}
      resource={tr.approval.resources[approval.action] ?? approval.action}
      secondsLeft={remaining}
      note={tr.approval.note}
      status={
        <>
          {error && (
            <p className="alert-error" role="alert">
              {errorText(error)}
            </p>
          )}
          {submitted && <p className="caption">{tr.approval.pending}</p>}
        </>
      }
      approveLabel={tr.approval.approveOnce}
      denyLabel={tr.approval.deny}
      approveDisabled={submitted || expired}
      denyDisabled={submitted}
      denyRef={denyRef}
      onApprove={() => void decide("approve")}
      onDeny={() => void decide("deny")}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          void decide("deny");
        }
      }}
    />
  );
}
