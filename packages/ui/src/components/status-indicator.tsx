import { cn } from "../lib/utils";

export type StatusTone = "neutral" | "ok" | "warning" | "error";

const DOT: Record<StatusTone, string> = {
  neutral: "bg-muted-foreground",
  ok: "bg-success",
  warning: "bg-warning",
  error: "bg-destructive",
};

/** Platform-independent status line: the text carries the meaning, the dot only repeats it. */
export function StatusIndicator({ tone, label }: { tone: StatusTone; label: string }) {
  return (
    <span data-slot="status" role="status" className="inline-flex items-center gap-2 text-sm">
      <span aria-hidden="true" className={cn("size-2 rounded-full", DOT[tone])} />
      {label}
    </span>
  );
}
