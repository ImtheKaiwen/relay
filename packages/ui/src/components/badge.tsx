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
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs",
        tone === "neutral" && "border-border text-muted-foreground",
        tone === "strong" && "border-primary bg-primary text-primary-foreground",
        tone === "warning" && "border-warning text-warning",
        tone === "error" && "border-destructive text-destructive",
        className,
      )}
      {...props}
    />
  );
}
