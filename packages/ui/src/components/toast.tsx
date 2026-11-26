import { CircleCheck, XIcon } from "lucide-react";
import { Toast as ToastPrimitive } from "radix-ui";
import { useSyncExternalStore } from "react";

/*
 * Transient confirmations on Radix Toast, rendered where the caller puts them (the header's free
 * space), so they cover no page content, approval or voice control. Success only: problems stay on screen as alerts. Sonner was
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

// Only the newest line is shown; "+N" counts the ones waiting behind it.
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
      {visible.map((entry, index) => (
        <ToastPrimitive.Root
          key={entry.id}
          data-slot="toast"
          onOpenChange={(open) => {
            if (!open) publish(entries.filter((item) => item.id !== entry.id));
          }}
          className="pointer-events-auto flex h-10 min-w-0 items-center gap-2 rounded-lg border border-input bg-popover pr-1 pl-3 text-sm text-popover-foreground shadow-sm"
        >
          <CircleCheck data-slot="toast-icon" className="size-4 shrink-0" aria-hidden="true" />
          {/* Narrow header: the words stay for screen readers, the action stays visible. */}
          <div data-slot="toast-body" className="min-w-0 flex-1 truncate @max-[13rem]/toast:sr-only">
            <ToastPrimitive.Title data-slot="toast-title" className="inline font-semibold">
              {entry.title}
            </ToastPrimitive.Title>
            {entry.description && (
              <ToastPrimitive.Description data-slot="toast-description" className="ml-2 inline text-muted-foreground @max-[22rem]/toast:sr-only">
                {entry.description}
              </ToastPrimitive.Description>
            )}
          </div>
          {index > 0 && (
            <span data-slot="toast-more" className="shrink-0 rounded-full bg-elevated px-1.5 text-xs leading-5 tabular-nums">
              +{index}
            </span>
          )}
          {entry.action && (
            <ToastPrimitive.Action
              data-slot="toast-action"
              altText={entry.action.label}
              onClick={entry.action.onSelect}
              className="h-8 shrink-0 rounded-md border border-input px-2.5 text-xs font-semibold whitespace-nowrap outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
            >
              {entry.action.label}
            </ToastPrimitive.Action>
          )}
          <ToastPrimitive.Close
            data-slot="toast-close"
            aria-label={closeLabel}
            className="grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            <XIcon className="size-4" aria-hidden="true" />
          </ToastPrimitive.Close>
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport
        data-slot="toast-viewport"
        label="Bildirimler ({hotkey})"
        className="m-0 flex w-full min-w-0 list-none flex-col p-0 outline-none"
      />
    </ToastPrimitive.Provider>
  );
}
