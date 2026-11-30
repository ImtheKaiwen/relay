import type { ComponentProps } from "react";
import { cn } from "../lib/utils";

export function Badge({
  className,
  tone = "neutral",
  ...props
}: ComponentProps<"span"> & { tone?: "neutral" | "strong" | "warning" | "error" }) {
  return (
    <span
      data-slot="badge"
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border px-3 text-xs leading-none font-medium whitespace-nowrap",
        tone === "neutral" && "border-border text-muted-foreground",
        tone === "strong" && "border-primary bg-primary text-primary-foreground",
        tone === "warning" && "border-warning/40 bg-warning/10 text-warning",
        tone === "error" && "border-destructive/40 bg-destructive/10 text-destructive",
        className,
      )}
      {...props}
    />
  );
}
