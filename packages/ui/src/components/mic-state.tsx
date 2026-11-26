import { Mic, MicOff } from "lucide-react";
import { cn } from "../lib/utils";

/** Microphone open or closed, told by icon, words and fill - never by colour. */
export function MicState({ on, label }: { on: boolean; label: string }) {
  return (
    <span
      data-slot="mic-state"
      data-on={on}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium whitespace-nowrap",
        on ? "border-primary bg-primary text-primary-foreground" : "border-border text-muted-foreground",
      )}
    >
      {on ? <Mic className="size-3.5" aria-hidden="true" /> : <MicOff className="size-3.5" aria-hidden="true" />}
      {label}
    </span>
  );
}
