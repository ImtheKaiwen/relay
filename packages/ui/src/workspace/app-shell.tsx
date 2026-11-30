import { Cpu, Monitor, Moon, PanelRightClose, PanelRightOpen, Sun } from "lucide-react";
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { BrandTile } from "../components/brand";
import { Button } from "../components/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "../components/resizable";
import { Sheet, SheetContent } from "../components/sheet";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "../components/sidebar";
import { StatusIndicator, type StatusTone } from "../components/status-indicator";
import { ThemeToggle } from "../components/theme-toggle";
import { useMediaQuery } from "../lib/media";
import type { ThemePreference } from "../theme/useTheme";
import { PAGE_IDS, PAGES, type PageId } from "./pages";
import { PANEL_WIDTH, panelRoom, WORKSPACE_MIN } from "./panel-fit";

/*
 * The frame of both apps: collapsible sidebar, dynamic workspace, optional transcript panel, and
 * the two things that must never disappear - pending approvals and the voice dock. Presentation
 * only: every value and action arrives as props.
 */

export interface TranscriptPanelProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  width: number;
  onWidthChange: (width: number) => void;
  content: ReactNode;
}

export interface AppShellProps {
  page: PageId;
  /** Header title (a sub-screen may differ from its page). */
  title: string;
  onNavigate: (page: PageId) => void;
  sidebarOpen: boolean;
  onSidebarOpenChange: (open: boolean) => void;
  /** Small counters beside navigation entries. */
  counts?: Partial<Record<PageId, number>> | undefined;
  model: { label: string; id: string } | null;
  onModel: () => void;
  connection: { tone: StatusTone; label: string };
  theme: ThemePreference;
  onTheme: (theme: ThemePreference) => void;
  /** Persistent status next to the title (for example the test provider warning). */
  headerStatus?: ReactNode;
  /** The toast list: one line in the header's free space, so it covers nothing. */
  notice?: ReactNode;
  panel: TranscriptPanelProps;
  /** Pending approval cards. Non-empty means: floating above the dock, over everything. */
  approvals?: ReactNode;
  /** Errors and warnings that belong to the session, shown on every page. */
  alerts?: ReactNode;
  dock: ReactNode;
  banner?: ReactNode;
  children: ReactNode;
}

const NEXT_THEME: Record<ThemePreference, ThemePreference> = { light: "dark", dark: "system", system: "light" };
const THEME_ICON = { light: Sun, dark: Moon, system: Monitor } as const;
const THEME_NAME = { light: "Açık", dark: "Koyu", system: "Sistem" } as const;

function NavItems({
  placement,
  page,
  onNavigate,
  counts,
}: Pick<AppShellProps, "page" | "onNavigate" | "counts"> & { placement: "main" | "footer" }) {
  return (
    <>
      {PAGE_IDS.filter((id) => PAGES[id].placement === placement).map((id) => {
        const { icon: Icon, title } = PAGES[id];
        const count = counts?.[id];
        return (
          <SidebarMenuItem key={id}>
            <SidebarMenuButton
              isActive={page === id}
              tooltip={title}
              onClick={() => {
                onNavigate(id);
              }}
            >
              <Icon aria-hidden="true" />
              <span data-slot="nav-label" className="truncate group-data-[collapsible=icon]:sr-only">
                {title}
              </span>
              {count ? <SidebarMenuBadge>{count}</SidebarMenuBadge> : null}
            </SidebarMenuButton>
          </SidebarMenuItem>
        );
      })}
    </>
  );
}

/** The live width of an element; null until it has a layout. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState<number | null>(null);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const read = () => {
      setWidth(element.clientWidth || null);
    };
    read();
    const observer = new ResizeObserver(read);
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);
  return [ref, width] as const;
}

/** On narrow windows the sidebar is a sheet, so its opener moves to the header. */
function MobileTrigger() {
  const { isMobile } = useSidebar();
  return isMobile ? <SidebarTrigger /> : null;
}

function SidebarBody(props: AppShellProps) {
  const { state, isMobile } = useSidebar();
  const collapsed = state === "collapsed" && !isMobile;
  const { model, onModel, connection, theme, onTheme } = props;
  const ThemeIcon = THEME_ICON[theme];
  return (
    <>
      <SidebarHeader className="h-14 flex-row items-center justify-between border-b border-transparent py-0 pr-2 pl-3.5 group-data-[collapsible=icon]:h-auto group-data-[collapsible=icon]:flex-col group-data-[collapsible=icon]:gap-3 group-data-[collapsible=icon]:px-3 group-data-[collapsible=icon]:py-3">
        <span data-slot="brand" className="flex items-center gap-3 text-foreground">
          <BrandTile />
          <span data-slot="brand-word" className="text-[1.0625rem] font-semibold tracking-[0.01em] group-data-[collapsible=icon]:sr-only">
            Relay
          </span>
        </span>
        <SidebarTrigger className="text-muted-foreground" />
      </SidebarHeader>
      <SidebarContent>
        <SidebarMenu>
          <NavItems placement="main" page={props.page} onNavigate={props.onNavigate} counts={props.counts} />
        </SidebarMenu>
      </SidebarContent>
      <SidebarFooter className="gap-2">
        <SidebarMenu>
          <NavItems placement="footer" page={props.page} onNavigate={props.onNavigate} counts={props.counts} />
        </SidebarMenu>
        <div data-slot="sidebar-status" className="flex flex-col gap-2 border-t border-sidebar-border pt-2">
          {model ? (
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  tooltip={`Model: ${model.label} · ${connection.label}`}
                  onClick={onModel}
                  title={model.id}
                  className="h-[3.25rem]"
                >
                  <span className="relative grid place-items-center">
                    <Cpu aria-hidden="true" />
                    {/* The rail has no room for the words: the dot repeats the state there. */}
                    {collapsed && (
                      <span
                        aria-hidden="true"
                        data-slot="connection-dot"
                        data-tone={connection.tone}
                        className="absolute -top-1 -right-1 size-2 rounded-full bg-foreground ring-2 ring-sidebar data-[tone=error]:bg-destructive data-[tone=neutral]:bg-input data-[tone=warning]:bg-warning"
                      />
                    )}
                  </span>
                  <span data-slot="model-block" className="min-w-0 leading-snug group-data-[collapsible=icon]:sr-only">
                    <span data-slot="model-name" className="block truncate font-semibold text-foreground">
                      {model.label}
                    </span>
                    <span data-slot="connection" title={`Bağlantı: ${connection.label}`} className="block text-xs font-normal text-subtle-foreground [&_[data-slot=status]]:gap-1.5 [&_[data-slot=status]]:text-xs">
                      <StatusIndicator tone={connection.tone} label={connection.label} />
                    </span>
                  </span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          ) : (
            <span
              data-slot="connection"
              title={`Bağlantı: ${connection.label}`}
              className="flex h-8 items-center px-3.5 text-muted-foreground group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:[&_[data-slot=status]]:gap-0 group-data-[collapsible=icon]:[&_[data-slot=status-label]]:sr-only"
            >
              <StatusIndicator tone={connection.tone} label={connection.label} />
            </span>
          )}
          {collapsed ? (
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  tooltip={`Tema: ${THEME_NAME[theme]}`}
                  aria-label={`Tema: ${THEME_NAME[theme]}. Değiştir`}
                  onClick={() => {
                    onTheme(NEXT_THEME[theme]);
                  }}
                >
                  <ThemeIcon aria-hidden="true" />
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          ) : (
            <div className="px-3">
              <ThemeToggle value={theme} onChange={onTheme} />
            </div>
          )}
        </div>
      </SidebarFooter>
    </>
  );
}

export function AppShell(props: AppShellProps) {
  const { page, panel, approvals, alerts, dock, banner, children, sidebarOpen, onSidebarOpenChange } = props;
  // The panel docks only while the workspace beside it keeps a usable width; otherwise a sheet.
  const [area, available] = useWidth();
  const room = panelRoom(available);
  const narrow = room === null;
  const urgent = Boolean(approvals);
  const allowed = PAGES[page].transcriptPanel;
  const docked = allowed && panel.open && !narrow;
  // The sheet has its own, unsaved state: it never opens by itself, and an arriving
  // approval closes it for good - an approval must never sit behind a modal sheet.
  const [sheetOpen, setSheetOpen] = useState(false);
  if (sheetOpen && (urgent || !narrow || !allowed)) setSheetOpen(false);
  const shown = narrow ? sheetOpen : panel.open;
  // Smaller desktop windows start with the icon rail so the workspace keeps its width. Opening the
  // labelled sidebar there is possible but not remembered; wide windows use the saved choice.
  const compact = useMediaQuery("(width < 1100px)");
  const [compactOpen, setCompactOpen] = useState(false);
  if (compactOpen && !compact) setCompactOpen(false);
  // The panel takes its size when it appears; drag updates are reported once the drag settles, so
  // the app does not re-render on every pointer move.
  const [initialWidth, setInitialWidth] = useState(panel.width);
  if (!docked && initialWidth !== panel.width) setInitialWidth(panel.width);
  const report = useRef<number | undefined>(undefined);
  useEffect(
    () => () => {
      window.clearTimeout(report.current);
    },
    [],
  );
  const PanelIcon = shown ? PanelRightClose : PanelRightOpen;
  const aside = useRef<HTMLElement>(null);
  // Fade the docked panel out before it is removed. Where animation is unavailable or unwanted
  // it closes at once; the panel's state is the app's either way.
  const closeDocked = () => {
    const element = aside.current;
    const still = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!element || typeof element.animate !== "function" || still) {
      panel.onOpenChange(false);
      return;
    }
    const leaving = element.animate(
      [
        { opacity: 1, transform: "none" },
        { opacity: 0, transform: "translateX(16px)" },
      ],
      { duration: 140, easing: "ease-in", fill: "forwards" },
    );
    const done = () => {
      panel.onOpenChange(false);
    };
    void leaving.finished.then(done, done);
  };

  return (
    <div data-slot="app-shell" className="flex h-full min-h-0 flex-col">
      {banner}
      <SidebarProvider open={compact ? compactOpen : sidebarOpen} onOpenChange={compact ? setCompactOpen : onSidebarOpenChange} mobileBlocked={urgent}>
        <Sidebar label="Ana gezinme">
          <SidebarBody {...props} />
        </Sidebar>
        <SidebarInset>
          <div ref={area} data-slot="workspace-area" className="flex min-h-0 flex-1">
          <ResizablePanelGroup orientation="horizontal">
            <ResizablePanel id="workspace" minSize={docked ? `${String(WORKSPACE_MIN)}px` : "0px"}>
              <div data-slot="workspace" className="flex h-full min-w-0 flex-col">
                <header data-slot="workspace-header" className="@container/header flex h-14 shrink-0 items-center gap-3 border-b border-border px-3 min-[900px]:px-4">
                  <MobileTrigger />
                  <h1 data-slot="workspace-title" className="shrink-0 text-base font-semibold tracking-tight">
                    {props.title}
                  </h1>
                  {/* Notifications use the header's free space: nothing of the page is covered. */}
                  <div data-slot="toast-region" className="@container/toast flex min-w-0 flex-1 justify-end">
                    {props.notice}
                  </div>
                  {props.headerStatus}
                  {allowed && (
                    <Button
                      variant={shown ? "secondary" : "outline"}
                      size="lg"
                      aria-pressed={shown}
                      aria-label="Transkript paneli"
                      disabled={narrow && urgent}
                      onClick={() => {
                        if (narrow) setSheetOpen(!sheetOpen);
                        else if (docked) closeDocked();
                        else panel.onOpenChange(!panel.open);
                      }}
                      className="h-9 gap-2 px-3"
                    >
                      <PanelIcon aria-hidden="true" />
                      <span data-slot="panel-toggle-label" className="@max-[34rem]/header:sr-only">
                        Transkript
                      </span>
                    </Button>
                  )}
                </header>
                {/* Approvals live inside this box, so they can never reach the dock. */}
                <div data-slot="workspace-body" className="relative flex min-h-0 flex-1 flex-col overflow-hidden">
                  {children}
                  {approvals && (
                    <div data-slot="approval-layer" className="pointer-events-none absolute inset-0 z-30 flex flex-col items-center justify-end gap-3 overflow-hidden p-3">
                      {approvals}
                    </div>
                  )}
                </div>
                {alerts && (
                  <div data-slot="session-alerts" className="flex max-h-32 shrink-0 flex-col gap-2 overflow-auto px-3 pb-2 min-[900px]:px-4">
                    {alerts}
                  </div>
                )}
                <div data-slot="dock-slot" className="shrink-0 px-3 pb-3 min-[900px]:px-4 min-[900px]:pb-4">
                  {dock}
                </div>
              </div>
            </ResizablePanel>
            {docked && <ResizableHandle aria-label="Transkript panelini yeniden boyutlandır" />}
            {docked && (
              <ResizablePanel
                id="transcript"
                defaultSize={`${String(Math.min(initialWidth, room))}px`}
                minSize={`${String(PANEL_WIDTH.min)}px`}
                maxSize={`${String(room)}px`}
                groupResizeBehavior="preserve-pixel-size"
                onResize={(size) => {
                  const width = Math.round(size.inPixels);
                  window.clearTimeout(report.current);
                  // Squeezed by a small window is not a choice: keep the width the user picked.
                  if (width >= room - 1 && panel.width > room) return;
                  report.current = window.setTimeout(() => {
                    panel.onWidthChange(width);
                  }, 250);
                }}
              >
                <aside ref={aside} data-slot="transcript-panel" aria-label="Canlı transkript" className="flex h-full animate-in flex-col bg-card fade-in-0 slide-in-from-right-4 duration-200 motion-reduce:animate-none">
                  {panel.content}
                </aside>
              </ResizablePanel>
            )}
          </ResizablePanelGroup>
          </div>
        </SidebarInset>
      </SidebarProvider>
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent title="Canlı transkript" closeLabel="Transkript panelini kapat">
          <div data-slot="transcript-panel" className="flex h-full min-h-0 flex-col">
            {panel.content}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
