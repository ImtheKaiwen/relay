import { type GroupProps, Group, Panel, type PanelProps, Separator, type SeparatorProps } from "react-resizable-panels";
import { cn } from "../lib/utils";

/*
 * shadcn/ui (MIT) resizable over react-resizable-panels (MIT). The library styles its drag cursor
 * with a constructed stylesheet (`adoptedStyleSheets`), which the release CSP permits; no <style>
 * element and no 'unsafe-inline' are needed.
 */
export function ResizablePanelGroup({ className, ...props }: GroupProps) {
  return <Group data-slot="resizable-panel-group" className={cn("size-full", className)} {...props} />;
}

export function ResizablePanel(props: PanelProps) {
  return <Panel data-slot="resizable-panel" {...props} />;
}

export function ResizableHandle({ className, ...props }: SeparatorProps) {
  return (
    <Separator
      data-slot="resizable-handle"
      className={cn(
        "relative flex w-px items-center justify-center bg-border outline-none after:absolute after:inset-y-0 after:left-1/2 after:w-2.5 after:-translate-x-1/2 focus-visible:bg-ring focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
      {...props}
    >
      <span data-slot="resizable-grip" aria-hidden="true" className="z-10 h-8 w-1 rounded-full bg-input" />
    </Separator>
  );
}
