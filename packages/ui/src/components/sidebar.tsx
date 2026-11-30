import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Slot, Tooltip as TooltipPrimitive } from "radix-ui";
import { type ComponentProps, createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useMediaQuery } from "../lib/media";
import { cn } from "../lib/utils";
import { Button } from "./button";
import { Sheet, SheetContent } from "./sheet";

/*
 * shadcn/ui (MIT) Sidebar, new-york-v4, adapted:
 * - no `document.cookie`: open state is controlled by the app, which decides where to keep it;
 * - laid out in flow instead of `position: fixed; height: 100svh`, so a banner above it works;
 * - no Input/Skeleton/Sub menu parts (nothing here uses them); labels are Turkish.
 * Behaviour kept: icon collapse with tooltips, rail, Ctrl/Cmd+B, Sheet below 768 px.
 */

interface SidebarState {
  state: "expanded" | "collapsed";
  isMobile: boolean;
  openMobile: boolean;
  setOpenMobile: (open: boolean) => void;
  toggleSidebar: () => void;
}

const SidebarContext = createContext<SidebarState | null>(null);

export function useSidebar(): SidebarState {
  const context = useContext(SidebarContext);
  if (!context) throw new Error("useSidebar must be used within a SidebarProvider");
  return context;
}

export function SidebarProvider({
  open,
  onOpenChange,
  mobileBlocked = false,
  className,
  children,
  ...props
}: ComponentProps<"div"> & {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Keep the narrow-window sheet closed (something more urgent is on screen). */
  mobileBlocked?: boolean;
}) {
  const isMobile = useMediaQuery("(width < 768px)");
  const [openMobile, setOpenMobileState] = useState(false);
  const setOpenMobile = useCallback((next: boolean) => {
    setOpenMobileState(next);
  }, []);
  const toggleSidebar = useCallback(() => {
    if (isMobile) setOpenMobileState((current) => !current);
    else onOpenChange(!open);
  }, [isMobile, onOpenChange, open]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === "b" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        toggleSidebar();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [toggleSidebar]);

  const value = useMemo<SidebarState>(
    () => ({
      state: open ? "expanded" : "collapsed",
      isMobile,
      openMobile: openMobile && !mobileBlocked,
      setOpenMobile,
      toggleSidebar,
    }),
    [open, isMobile, openMobile, mobileBlocked, setOpenMobile, toggleSidebar],
  );

  return (
    <SidebarContext.Provider value={value}>
      <TooltipPrimitive.Provider delayDuration={200}>
        <div data-slot="sidebar-wrapper" className={cn("flex min-h-0 w-full flex-1", className)} {...props}>
          {children}
        </div>
      </TooltipPrimitive.Provider>
    </SidebarContext.Provider>
  );
}

export function Sidebar({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  const { isMobile, state, openMobile, setOpenMobile } = useSidebar();

  if (isMobile) {
    return (
      <Sheet open={openMobile} onOpenChange={setOpenMobile}>
        <SheetContent side="left" title={label} data-mobile="true" className="w-64 bg-sidebar text-sidebar-foreground">
          <nav data-slot="sidebar" aria-label={label} className="group flex h-full w-full flex-col" data-collapsible="">
            {children}
          </nav>
        </SheetContent>
      </Sheet>
    );
  }

  return (
    <nav
      data-slot="sidebar"
      aria-label={label}
      data-state={state}
      data-collapsible={state === "collapsed" ? "icon" : ""}
      className={cn(
        "group relative flex h-full w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 ease-linear data-[state=collapsed]:w-16 motion-reduce:transition-none",
        className,
      )}
    >
      {children}
      <SidebarRail />
    </nav>
  );
}

export function SidebarTrigger({ className, onClick, ...props }: ComponentProps<typeof Button>) {
  const { toggleSidebar, state, isMobile, openMobile } = useSidebar();
  const closed = isMobile ? !openMobile : state === "collapsed";
  const label = closed ? "Kenar çubuğunu aç" : "Kenar çubuğunu daralt";
  const Icon = closed ? PanelLeftOpen : PanelLeftClose;
  return (
    <Button
      data-slot="sidebar-trigger"
      variant="ghost"
      size="icon"
      aria-label={label}
      aria-keyshortcuts="Control+B"
      title={`${label} (Ctrl+B)`}
      className={cn("size-9", className)}
      onClick={(event) => {
        onClick?.(event);
        toggleSidebar();
      }}
      {...props}
    >
      <Icon aria-hidden="true" className="size-[1.125rem]" />
    </Button>
  );
}

/** Pointer-only strip on the edge; the keyboard uses the trigger or Ctrl+B. */
function SidebarRail() {
  const { toggleSidebar } = useSidebar();
  return (
    <button
      type="button"
      data-slot="sidebar-rail"
      tabIndex={-1}
      aria-hidden="true"
      onClick={toggleSidebar}
      className="absolute inset-y-0 -right-1.5 z-20 w-3 cursor-w-resize after:absolute after:inset-y-0 after:left-1/2 after:w-0.5 hover:after:bg-input group-data-[state=collapsed]:cursor-e-resize"
    />
  );
}

export function SidebarInset({ className, ...props }: ComponentProps<"main">) {
  return <main data-slot="sidebar-inset" className={cn("flex min-w-0 flex-1 flex-col bg-background", className)} {...props} />;
}

export function SidebarHeader({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="sidebar-header" className={cn("flex flex-col gap-2 p-3", className)} {...props} />;
}

export function SidebarContent({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="sidebar-content" className={cn("flex min-h-0 flex-1 flex-col gap-2 overflow-x-hidden overflow-y-auto px-3", className)} {...props} />;
}

export function SidebarFooter({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="sidebar-footer" className={cn("flex flex-col gap-1 border-t border-sidebar-border p-3", className)} {...props} />;
}

export function SidebarMenu({ className, ...props }: ComponentProps<"ul">) {
  return <ul data-slot="sidebar-menu" className={cn("flex w-full min-w-0 list-none flex-col gap-1 p-0", className)} {...props} />;
}

export function SidebarMenuItem({ className, ...props }: ComponentProps<"li">) {
  return <li data-slot="sidebar-menu-item" className={cn("relative", className)} {...props} />;
}

export function SidebarMenuButton({
  asChild = false,
  isActive = false,
  tooltip,
  className,
  onClick,
  ...props
}: ComponentProps<"button"> & {
  asChild?: boolean;
  isActive?: boolean;
  /** Shown only while the sidebar is collapsed to icons. */
  tooltip?: string;
}) {
  const Comp = asChild ? Slot.Root : "button";
  const { isMobile, state, setOpenMobile } = useSidebar();
  const button = (
    <Comp
      data-slot="sidebar-menu-button"
      data-active={isActive}
      aria-current={isActive ? "page" : undefined}
      type="button"
      className={cn(
        "flex h-10 w-full items-center gap-3 overflow-hidden rounded-lg px-3 text-left text-sm font-medium text-muted-foreground outline-none transition-colors duration-150 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:ring-2 focus-visible:ring-ring data-[active=true]:bg-sidebar-accent data-[active=true]:font-semibold data-[active=true]:text-sidebar-accent-foreground group-data-[collapsible=icon]:size-10 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0 [&_svg]:size-[1.125rem] [&_svg]:shrink-0",
        className,
      )}
      onClick={(event) => {
        onClick?.(event);
        setOpenMobile(false);
      }}
      {...props}
    />
  );
  if (!tooltip) return button;
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{button}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          data-slot="tooltip"
          side="right"
          sideOffset={8}
          hidden={state !== "collapsed" || isMobile}
          className="z-50 rounded-md border border-border bg-popover px-2 py-1 text-xs text-popover-foreground shadow-md"
        >
          {tooltip}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}

export function SidebarMenuBadge({ className, ...props }: ComponentProps<"span">) {
  return (
    <span
      data-slot="sidebar-menu-badge"
      className={cn(
        "ml-auto min-w-5 rounded-full bg-elevated px-1.5 text-center text-xs leading-5 font-medium tabular-nums group-data-[collapsible=icon]:hidden",
        className,
      )}
      {...props}
    />
  );
}
