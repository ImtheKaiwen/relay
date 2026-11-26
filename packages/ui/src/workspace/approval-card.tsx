import { Clock, ShieldCheck } from "lucide-react";
import type { ComponentProps, ReactNode, Ref } from "react";
import { Button } from "../components/button";
import { cn } from "../lib/utils";

/**
 * Presentation of one approval request. Rules (expiry, one decision, Esc denies) stay with the
 * caller; the card has no close button, so it can only be answered or expire - never dismissed
 * into an approval. The actions stay visible however short the window is.
 */
export function ApprovalCardView({
  titleId,
  title,
  operation,
  summary,
  details,
  resource,
  secondsLeft,
  note,
  status,
  approveLabel,
  denyLabel,
  approveDisabled,
  denyDisabled,
  onApprove,
  onDeny,
  denyRef,
  className,
  ...props
}: Omit<ComponentProps<"section">, "title"> & {
  titleId: string;
  title: string;
  /** What kind of operation, e.g. "Görev ekle". */
  operation: string;
  /** The real target: the task's title or the operation's summary. */
  summary: string;
  details?: ReactNode;
  resource: string;
  secondsLeft: number | null;
  note: string;
  status?: ReactNode;
  approveLabel: string;
  denyLabel: string;
  approveDisabled?: boolean;
  denyDisabled?: boolean;
  onApprove: () => void;
  onDeny: () => void;
  denyRef?: Ref<HTMLButtonElement>;
}) {
  return (
    <section
      data-slot="approval"
      role="alertdialog"
      aria-modal="false"
      aria-labelledby={titleId}
      className={cn(
        "pointer-events-auto flex min-h-0 w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-input bg-popover text-popover-foreground shadow-lg",
        className,
      )}
      {...props}
    >
      <div data-slot="approval-body" className="flex min-h-0 flex-col gap-4 overflow-auto p-5 [@media(max-height:599px)]:gap-2 [@media(max-height:599px)]:p-3 [@media(max-height:479px)]:gap-1">
        <div data-slot="approval-head" className="flex items-center gap-3">
          <span data-slot="approval-icon" aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground [@media(max-height:599px)]:size-8 [@media(max-height:479px)]:hidden">
            <ShieldCheck className="size-5" />
          </span>
          <div data-slot="approval-heading" className="min-w-0">
            <h2 id={titleId} data-slot="approval-title" className="text-lg leading-6 font-semibold tracking-tight">
              {title}
            </h2>
            <p data-slot="approval-operation" className="text-sm text-muted-foreground [@media(max-height:479px)]:hidden">
              {operation}
            </p>
          </div>
        </div>
        <div data-slot="approval-target" className="shrink-0 rounded-xl bg-elevated px-4 py-3 [@media(max-height:479px)]:px-3 [@media(max-height:479px)]:py-1">
          <p data-slot="approval-summary" className="text-xl leading-7 font-semibold break-words [@media(max-height:479px)]:text-base [@media(max-height:479px)]:leading-6">
            {summary}
          </p>
          {details}
        </div>
        <dl data-slot="approval-facts" className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt data-slot="approval-term" className="text-subtle-foreground">
            Etkilenen kaynak
          </dt>
          <dd data-slot="approval-value" className="m-0">
            {resource}
          </dd>
          {secondsLeft !== null && (
            <>
              <dt data-slot="approval-term" className="text-subtle-foreground">
                Süre
              </dt>
              <dd data-slot="approval-value" aria-live="off" className="m-0 flex items-center gap-1.5 tabular-nums">
                <Clock className="size-3.5" aria-hidden="true" />
                {secondsLeft > 0 ? `${String(secondsLeft)} sn` : "Süre doldu"}
              </dd>
            </>
          )}
        </dl>
        <p data-slot="approval-note" className="text-xs text-muted-foreground">
          {note}
        </p>
        {status}
      </div>
      <div data-slot="approval-actions" className="grid shrink-0 grid-cols-2 gap-2 border-t border-border p-4 [@media(max-height:599px)]:p-2">
        <Button ref={denyRef} size="lg" variant="outline" disabled={denyDisabled} onClick={onDeny}>
          {denyLabel}
        </Button>
        <Button size="lg" disabled={approveDisabled} onClick={onApprove}>
          {approveLabel}
        </Button>
      </div>
    </section>
  );
}
