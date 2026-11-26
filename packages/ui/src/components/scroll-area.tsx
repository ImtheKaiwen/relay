import { ScrollArea as ScrollAreaPrimitive } from "radix-ui";
import { type ComponentProps, useContext } from "react";
import { StyleNonceContext } from "../csp/nonce";
import { cn } from "../lib/utils";

export function ScrollArea({
  className,
  children,
  viewportLabel,
  ...props
}: ComponentProps<typeof ScrollAreaPrimitive.Root> & { viewportLabel: string }) {
  // The viewport renders a <style> element; under the release CSP it needs the nonce.
  const nonce = useContext(StyleNonceContext);
  return (
    <ScrollAreaPrimitive.Root
      data-slot="scroll-area"
      className={cn("relative overflow-hidden", className)}
      {...props}
    >
      <ScrollAreaPrimitive.Viewport
        data-slot="scroll-area-viewport"
        {...(nonce ? { nonce } : {})}
        tabIndex={0}
        role="region"
        aria-label={viewportLabel}
        className="size-full rounded-[inherit] outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {children}
      </ScrollAreaPrimitive.Viewport>
      <ScrollAreaPrimitive.ScrollAreaScrollbar
        data-slot="scroll-area-scrollbar"
        orientation="vertical"
        className="flex h-full w-2.5 touch-none p-px select-none"
      >
        <ScrollAreaPrimitive.ScrollAreaThumb
          data-slot="scroll-area-thumb"
          className="relative flex-1 rounded-full bg-input"
        />
      </ScrollAreaPrimitive.ScrollAreaScrollbar>
      <ScrollAreaPrimitive.Corner />
    </ScrollAreaPrimitive.Root>
  );
}
