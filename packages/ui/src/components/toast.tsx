import { CircleCheck, XIcon } from "lucide-react";
import { Toast as ToastPrimitive } from "radix-ui";
import { useSyncExternalStore } from "react";

/*
 * Transient confirmations on Radix Toast, rendered where the caller puts them (the top of the page
 * area), so they can never cover the voice dock or an approval. Success only: problems stay on screen as alerts. Sonner was
 * rejected: it inserts its stylesheet without a nonce, which the release CSP blocks (WP-05B).
 */
export interface ToastMessage {
  title: string;
  description?: string;
  /** A real, working follow-up only (for example "show the task"); never an undo that does not exist. */
  action?: { label: string; onSelect: () => void };
}

interface Entry extends ToastMessage {
  id: number;
}

// Newest last; older ones stay stacked above it until they time out or are dismissed.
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
          className="pointer-events-auto grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 rounded-xl border border-input bg-popover p-3 text-sm text-popover-foreground shadow-md"
        >
          <span data-slot="toast-icon" aria-hidden="true" className="grid size-7 place-items-center rounded-full bg-elevated">
            <CircleCheck className="size-4" />
          </span>
          <div data-slot="toast-body" className="min-w-0 self-center">
            <ToastPrimitive.Title data-slot="toast-title" className="font-semibold">
              {entry.title}
            </ToastPrimitive.Title>
            {entry.description && (
              <ToastPrimitive.Description data-slot="toast-description" className="truncate text-muted-foreground">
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
          {entry.action && (
            <ToastPrimitive.Action
              data-slot="toast-action"
              altText={entry.action.label}
              onClick={entry.action.onSelect}
              className="col-start-2 h-8 justify-self-start rounded-md border border-input px-3 text-xs font-semibold outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
            >
              {entry.action.label}
            </ToastPrimitive.Action>
          )}
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport
        data-slot="toast-viewport"
        className="m-0 flex w-full min-w-0 list-none flex-col gap-2 p-0 outline-none"
      />
    </ToastPrimitive.Provider>
  );
}
