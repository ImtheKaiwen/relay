import { useEffect, useState } from "react";
import { Button } from "../components/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "../components/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "../components/popover";
import { ScrollArea } from "../components/scroll-area";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/select";
import { StatusIndicator } from "../components/status-indicator";
import { toast, Toaster } from "../components/toast";
import { type ThemePreference, useTheme } from "../theme/useTheme";

const THEMES: { value: ThemePreference; label: string }[] = [
  { value: "system", label: "Sistem" },
  { value: "light", label: "Açık" },
  { value: "dark", label: "Koyu" },
];

/** Counts CSP violations seen by this document; the release CSP must keep it at zero. */
function useCspViolations(): string[] {
  const [violations, setViolations] = useState<string[]>([]);
  useEffect(() => {
    const onViolation = (event: SecurityPolicyViolationEvent) => {
      setViolations((current) => [...current, event.effectiveDirective].slice(-50));
    };
    document.addEventListener("securitypolicyviolation", onViolation);
    return () => {
      document.removeEventListener("securitypolicyviolation", onViolation);
    };
  }, []);
  return violations;
}

/**
 * One screen that exercises the shared components. Used by the web preview and by the packaged
 * CSP probe. It holds no product logic and talks to no runtime, provider or host.
 */
export function Showcase({
  platformLabel,
  showCspCounter = false,
}: {
  platformLabel: string;
  /** Only meaningful where a CSP is enforced (the packaged probe). */
  showCspCounter?: boolean;
}) {
  const [theme, setTheme] = useState<ThemePreference>("system");
  const violations = useCspViolations();
  useTheme(theme);

  return (
    <main data-slot="showcase" className="mx-auto flex max-w-3xl flex-col gap-6 p-6 text-foreground">
      <header data-slot="showcase-header" className="flex flex-wrap items-center justify-between gap-3">
        <StatusIndicator tone="neutral" label={platformLabel} />
        {showCspCounter && (
          <StatusIndicator
            tone={violations.length === 0 ? "ok" : "error"}
            label={`CSP ihlali: ${String(violations.length)}`}
          />
        )}
      </header>

      <section data-slot="card" className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card p-4">
        <Select
          value={theme}
          onValueChange={(value) => {
            setTheme(value as ThemePreference);
          }}
        >
          <SelectTrigger aria-label="Tema">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {THEMES.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Dialog>
          <DialogTrigger asChild>
            <Button>Diyaloğu aç</Button>
          </DialogTrigger>
          <DialogContent closeLabel="Kapat">
            <DialogTitle>Örnek diyalog</DialogTitle>
            <DialogDescription>
              Odak bu pencerede kalır, Esc kapatır, arka plan kaydırılamaz.
            </DialogDescription>
            <div data-slot="dialog-actions" className="flex justify-end gap-2">
              <DialogClose asChild>
                <Button variant="outline">Vazgeç</Button>
              </DialogClose>
              <DialogClose asChild>
                <Button>Tamam</Button>
              </DialogClose>
            </div>
          </DialogContent>
        </Dialog>

        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline">Açılır bilgi</Button>
          </PopoverTrigger>
          <PopoverContent>Bu bir açılır paneldir. Esc ile kapanır.</PopoverContent>
        </Popover>

        <Button
          variant="secondary"
          onClick={() => {
            toast({ title: "Örnek bildirim", description: "Gerçek bir işlem yapılmadı." });
          }}
        >
          Bildirim göster
        </Button>
      </section>

      <ScrollArea viewportLabel="Örnek liste" className="h-48 rounded-lg border border-border bg-card">
        <ul data-slot="showcase-list" className="m-0 list-none p-3 text-sm">
          {Array.from({ length: 30 }, (_, index) => (
            <li key={index} className="py-1">
              Örnek satır {index + 1}
            </li>
          ))}
        </ul>
      </ScrollArea>

      <Toaster label="Bildirim" closeLabel="Bildirimi kapat" />
    </main>
  );
}
