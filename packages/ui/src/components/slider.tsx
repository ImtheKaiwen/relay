import { Slider as SliderPrimitive } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "../lib/utils";

// shadcn/ui (MIT) slider, new-york-v4 registry; one thumb, imports adapted to this package.
export function Slider({
  className,
  thumbLabel,
  valueText,
  ...props
}: ComponentProps<typeof SliderPrimitive.Root> & {
  /** The thumb is the focusable control, so the name and the spoken value belong to it. */
  thumbLabel: string;
  valueText?: string;
}) {
  return (
    <SliderPrimitive.Root
      data-slot="slider"
      className={cn("relative flex h-5 w-full touch-none items-center select-none data-[disabled]:opacity-50", className)}
      {...props}
    >
      <SliderPrimitive.Track data-slot="slider-track" className="relative h-1.5 w-full grow overflow-hidden rounded-full bg-input">
        <SliderPrimitive.Range data-slot="slider-range" className="absolute h-full bg-primary" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        data-slot="slider-thumb"
        aria-label={thumbLabel}
        aria-valuetext={valueText}
        className="block size-4 shrink-0 rounded-full border-2 border-primary bg-background shadow-sm ring-ring/50 outline-none hover:ring-4 focus-visible:ring-4"
      />
    </SliderPrimitive.Root>
  );
}
