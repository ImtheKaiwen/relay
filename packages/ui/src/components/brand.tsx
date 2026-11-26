import { cn } from "../lib/utils";

/** Relay's own mark: a signal passed on (two arcs around a core). Brand-neutral geometry. */
export function BrandMark({ className }: { className?: string }) {
  const arc = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" } as const;
  return (
    <svg data-slot="brand-mark" viewBox="0 0 24 24" aria-hidden="true" className={cn("size-6 shrink-0", className)}>
      <circle cx="12" cy="12" r="3.5" style={{ fill: "currentColor" }} />
      <path d="M12 3a9 9 0 0 1 9 9" style={arc} />
      <path d="M12 21a9 9 0 0 1-9-9" style={arc} />
    </svg>
  );
}
