import { cn } from "../lib/utils";

export type StatusTone = "neutral" | "ok" | "warning" | "error";

// Normal states are told apart by brightness and shape, not hue; only warning and error use colour.
const DOT: Record<StatusTone, string> = {
  neutral: "border-2 border-input",
  ok: "bg-foreground",
  warning: "bg-warning",
  error: "bg-destructive",
};

/** Platform-independent status line: the text carries the meaning, the dot only repeats it. */
export function StatusIndicator({ tone, label }: { tone: StatusTone; label: string }) {
  return (
    <span data-slot="status" role="status" className="inline-flex items-center gap-2 text-sm">
      <span aria-hidden="true" className={cn("size-2 rounded-full", DOT[tone])} />
      <span data-slot="status-label">{label}</span>
    </span>
  );
}
