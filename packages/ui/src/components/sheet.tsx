import { XIcon } from "lucide-react";
import { Dialog as SheetPrimitive } from "radix-ui";
import { type ComponentProps, type ReactNode, useRef } from "react";
import { cn } from "../lib/utils";

/*
 * shadcn/ui (MIT) sheet, new-york-v4, on Radix Dialog. Used only on narrow windows. The title is
 * required (screen readers) and the close label is a prop. Scroll locking inserts a <style> that
 * takes the CSP nonce through get-nonce (csp/nonce.ts).
 */
export const Sheet = SheetPrimitive.Root;

export function SheetContent({
  side = "right",
  title,
  closeLabel,
  className,
  children,
  ...props
}: Omit<ComponentProps<typeof SheetPrimitive.Content>, "title"> & {
  side?: "left" | "right";
  title: ReactNode;
  /** Omit to render no close button (the content provides its own). */
  closeLabel?: string;
}) {
  // These sheets are opened by state, not by a Radix trigger, so Radix has nothing to return the
  // focus to. Remember who opened it; a pending approval takes precedence over that.
  const opener = useRef<HTMLElement | null>(null);
  return (
    <SheetPrimitive.Portal>
      <SheetPrimitive.Overlay data-slot="sheet-overlay" className="fixed inset-0 z-50 bg-black/55 duration-200 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0 motion-reduce:animate-none" />
      <SheetPrimitive.Content
        data-slot="sheet-content"
        aria-describedby={undefined}
        onOpenAutoFocus={() => {
          opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          // The first approval button is "deny".
          const urgent = document.querySelector<HTMLElement>("[data-slot=approval-actions] button");
          (urgent ?? opener.current)?.focus();
        }}
        className={cn(
          "fixed inset-y-0 z-50 flex w-[min(23rem,88vw)] flex-col bg-card text-card-foreground shadow-lg outline-none duration-200 data-[state=closed]:animate-out data-[state=open]:animate-in motion-reduce:animate-none",
          side === "right"
            ? "right-0 border-l border-border data-[state=closed]:slide-out-to-right data-[state=open]:slide-in-from-right"
            : "left-0 border-r border-border data-[state=closed]:slide-out-to-left data-[state=open]:slide-in-from-left",
          className,
        )}
        {...props}
      >
        <SheetPrimitive.Title data-slot="sheet-title" className="sr-only">
          {title}
        </SheetPrimitive.Title>
        {children}
        {closeLabel && (
          <SheetPrimitive.Close
            data-slot="sheet-close"
            aria-label={closeLabel}
            className="absolute top-2 right-2 grid size-8 place-items-center rounded-md text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            <XIcon className="size-4" aria-hidden="true" />
          </SheetPrimitive.Close>
        )}
      </SheetPrimitive.Content>
    </SheetPrimitive.Portal>
  );
}
