import { XIcon } from "lucide-react";
import { Toast as ToastPrimitive } from "radix-ui";
import { useSyncExternalStore } from "react";

/*
 * Transient notifications on Radix Toast. Sonner was rejected: it inserts its stylesheet without
 * a nonce, which the release CSP blocks (verified in the packaged app, WP-05B).
 * Errors that need an action do not belong here; they stay on screen as alerts.
 */
export interface ToastMessage {
  title: string;
  description?: string;
}

interface Entry extends ToastMessage {
  id: number;
}

const MAX_VISIBLE = 3;
let entries: readonly Entry[] = [];
let nextId = 0;
const listeners = new Set<() => void>();

function publish(next: readonly Entry[]): void {
  entries = next;
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function toast(message: ToastMessage): void {
  nextId += 1;
  publish([...entries, { ...message, id: nextId }].slice(-MAX_VISIBLE));
}

export function Toaster({ closeLabel, label }: { closeLabel: string; label: string }) {
  const visible = useSyncExternalStore(subscribe, () => entries);
  return (
    <ToastPrimitive.Provider label={label} duration={5000}>
      {visible.map((entry) => (
        <ToastPrimitive.Root
          key={entry.id}
          data-slot="toast"
          onOpenChange={(open) => {
            if (!open) publish(entries.filter((item) => item.id !== entry.id));
          }}
          className="relative grid gap-1 rounded-md border border-border bg-popover py-3 pr-10 pl-4 text-sm text-popover-foreground shadow-md"
        >
          <ToastPrimitive.Title data-slot="toast-title" className="font-medium">
            {entry.title}
          </ToastPrimitive.Title>
          {entry.description && (
            <ToastPrimitive.Description data-slot="toast-description" className="text-muted-foreground">
              {entry.description}
            </ToastPrimitive.Description>
          )}
          <ToastPrimitive.Close
            data-slot="toast-close"
            aria-label={closeLabel}
            className="absolute top-2 right-2 grid size-6 place-items-center rounded-md text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            <XIcon className="size-4" aria-hidden="true" />
          </ToastPrimitive.Close>
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport
        data-slot="toast-viewport"
        className="fixed top-16 left-1/2 z-[60] m-0 flex w-[min(22rem,calc(100%-2rem))] -translate-x-1/2 list-none flex-col gap-2 p-0 outline-none"
      />
    </ToastPrimitive.Provider>
  );
}
