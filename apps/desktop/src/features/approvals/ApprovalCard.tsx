import { ApprovalFrame, Button } from "@relay/ui";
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
 * runtime emits `approval.resolved` (no optimistic success). ESC = deny.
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
  const expired = remaining === 0;

  return (
    <ApprovalFrame
      role="alertdialog"
      aria-modal="false"
      aria-labelledby={`approval-${approval.approval_id}`}
      onKeyDown={(event) => {
        if (event.key === "Escape") void decide("deny");
      }}
    >
      <strong id={`approval-${approval.approval_id}`} className="text-base leading-6">
        {tr.approval.title}: {tr.approval.actions[approval.action] ?? approval.action}
      </strong>
      {(title !== null || dueAt !== null) && (
        <dl className="approval-target">
          {title !== null && (
            <>
              <dt>Başlık</dt>
              <dd className="approval-title">{title}</dd>
            </>
          )}
          {dueAt !== null && (
            <>
              <dt>Tarih</dt>
              <dd>{formatWhen(dueAt)}</dd>
            </>
          )}
        </dl>
      )}
      <p className="caption">{tr.approval.risk}</p>
      {error && (
        <p className="alert-error" role="alert">
          {errorText(error)}
        </p>
      )}
      {submitted && <p className="caption">{tr.approval.pending}</p>}
      <div className="approval-actions">
        <Button size="lg" disabled={submitted || expired} onClick={() => void decide("approve")}>
          {tr.approval.approveOnce}
        </Button>
        <Button ref={denyRef} size="lg" variant="outline" disabled={submitted} onClick={() => void decide("deny")}>
          {tr.approval.deny}
        </Button>
      </div>
      <p className="caption" aria-live="off">
        {tr.approval.expires}: {remaining} sn
      </p>
    </ApprovalFrame>
  );
}
