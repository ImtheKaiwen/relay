import { Monitor, Moon, Sun } from "lucide-react";
import type { ThemePreference } from "../theme/useTheme";
import { cn } from "../lib/utils";
import { Hint } from "./tooltip";

const OPTIONS = [
  { value: "light", label: "Açık tema", Icon: Sun },
  { value: "dark", label: "Koyu tema", Icon: Moon },
  { value: "system", label: "Sistem teması", Icon: Monitor },
] as const;

export function ThemeToggle({
  value,
  onChange,
}: {
  value: ThemePreference;
  onChange: (value: ThemePreference) => void;
}) {
  return (
    <div data-slot="theme-toggle" role="group" aria-label="Tema" className="inline-flex h-8 items-center gap-0.5 rounded-lg border border-sidebar-border p-0.5">
      {OPTIONS.map(({ value: option, label, Icon }) => (
        <Hint key={option} label={label}>
          <button
            type="button"
            data-slot="theme-option"
            aria-label={label}
            aria-pressed={value === option}
            onClick={() => {
              onChange(option);
            }}
            className={cn(
              "grid h-[1.625rem] w-8 place-items-center rounded-md transition-colors text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
              value === option && "bg-sidebar-accent text-foreground",
            )}
          >
            <Icon className="size-3.5" aria-hidden="true" />
          </button>
        </Hint>
      ))}
    </div>
  );
}
