import { CircleCheck, XIcon } from "lucide-react";
import { Toast as ToastPrimitive } from "radix-ui";
import { useSyncExternalStore } from "react";

/*
 * Transient confirmations on Radix Toast, rendered where the caller puts them (the app header), so
 * they never float over a control. Success only: problems stay on screen as alerts. Sonner was
 * rejected: it inserts its stylesheet without a nonce, which the release CSP blocks (WP-05B).
 */
export interface ToastMessage {
  title: string;
  description?: string;
}

interface Entry extends ToastMessage {
  id: number;
}

// One line: the newest confirmation replaces the previous one.
const MAX_VISIBLE = 1;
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
          className="flex h-11 min-w-0 items-center gap-2 rounded-lg border border-input bg-popover pr-1.5 pl-3 text-sm text-popover-foreground shadow-md"
        >
          <CircleCheck className="size-4 shrink-0" aria-hidden="true" />
          <div data-slot="toast-body" className="min-w-0 flex-1 truncate">
            <ToastPrimitive.Title data-slot="toast-title" className="inline font-semibold">
              {entry.title}
            </ToastPrimitive.Title>
            {entry.description && (
              <ToastPrimitive.Description data-slot="toast-description" className="ml-2 inline text-muted-foreground">
                {entry.description}
              </ToastPrimitive.Description>
            )}
          </div>
          <ToastPrimitive.Close
            data-slot="toast-close"
            aria-label={closeLabel}
            className="grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            <XIcon className="size-4" aria-hidden="true" />
          </ToastPrimitive.Close>
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport
        data-slot="toast-viewport"
        className="m-0 flex w-full min-w-0 list-none flex-col p-0 outline-none"
      />
    </ToastPrimitive.Provider>
  );
}
