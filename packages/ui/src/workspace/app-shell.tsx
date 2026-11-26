import { Cpu, Monitor, Moon, PanelRightClose, PanelRightOpen, Sun } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { BrandMark } from "../components/brand";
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

/*
 * The frame of both apps: collapsible sidebar, dynamic workspace, optional transcript panel, and
 * the two things that must never disappear - pending approvals and the voice dock. Presentation
 * only: every value and action arrives as props.
 */

export const PANEL_WIDTH = { min: 280, default: 352, max: 560 } as const;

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
  /** The toast list: top right of the page area, below approvals, never over the dock. */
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
      <SidebarHeader className="flex-row items-center justify-between group-data-[collapsible=icon]:flex-col">
        <span data-slot="brand" className="flex items-center gap-2.5 px-1 text-foreground">
          <BrandMark />
          <span data-slot="brand-word" className="text-[0.9375rem] font-semibold tracking-[0.24em] group-data-[collapsible=icon]:sr-only">
            RELAY
          </span>
        </span>
        <SidebarTrigger />
      </SidebarHeader>
      <SidebarContent>
        <SidebarMenu>
          <NavItems placement="main" page={props.page} onNavigate={props.onNavigate} counts={props.counts} />
        </SidebarMenu>
      </SidebarContent>
      <SidebarFooter>
        <SidebarMenu>
          {model && (
            <SidebarMenuItem>
              <SidebarMenuButton tooltip={`Model: ${model.label}`} onClick={onModel} title={model.id} className="h-12">
                <Cpu aria-hidden="true" />
                <span data-slot="model-block" className="min-w-0 leading-tight group-data-[collapsible=icon]:sr-only">
                  <span data-slot="model-caption" className="block text-xs font-normal text-subtle-foreground">
                    Model
                  </span>
                  <span data-slot="model-name" className="block truncate font-semibold text-foreground">
                    {model.label}
                  </span>
                </span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          )}
        </SidebarMenu>
        <span
          data-slot="connection"
          title={`Bağlantı: ${connection.label}`}
          className="flex h-8 items-center px-3.5 text-muted-foreground group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:[&_[data-slot=status]]:gap-0 group-data-[collapsible=icon]:[&_[data-slot=status-label]]:sr-only"
        >
          <StatusIndicator tone={connection.tone} label={connection.label} />
        </span>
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
          <ThemeToggle value={theme} onChange={onTheme} />
        )}
        <SidebarMenu>
          <NavItems placement="footer" page={props.page} onNavigate={props.onNavigate} counts={props.counts} />
        </SidebarMenu>
      </SidebarFooter>
    </>
  );
}

export function AppShell(props: AppShellProps) {
  const { page, panel, approvals, alerts, dock, banner, children, sidebarOpen, onSidebarOpenChange } = props;
  // Below this width a side panel would crush the workspace: it becomes a sheet.
  const narrow = useMediaQuery("(max-width: 899px)");
  const urgent = Boolean(approvals);
  const allowed = PAGES[page].transcriptPanel;
  const docked = allowed && panel.open && !narrow;
  // The narrow-window sheet has its own, unsaved state: it never opens by itself, and an arriving
  // approval closes it for good - an approval must never sit behind a modal sheet.
  const [sheetOpen, setSheetOpen] = useState(false);
  if (sheetOpen && (urgent || !narrow || !allowed)) setSheetOpen(false);
  const shown = narrow ? sheetOpen : panel.open;
  // Smaller desktop windows start with the icon rail so the workspace keeps its width. Opening the
  // labelled sidebar there is possible but not remembered; wide windows use the saved choice.
  const compact = useMediaQuery("(max-width: 1099px)");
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

  return (
    <div data-slot="app-shell" className="flex h-full min-h-0 flex-col">
      {banner}
      <SidebarProvider open={compact ? compactOpen : sidebarOpen} onOpenChange={compact ? setCompactOpen : onSidebarOpenChange} mobileBlocked={urgent}>
        <Sidebar label="Ana gezinme">
          <SidebarBody {...props} />
        </Sidebar>
        <SidebarInset>
          <ResizablePanelGroup orientation="horizontal">
            <ResizablePanel id="workspace" minSize="360px">
              <div data-slot="workspace" className="flex h-full min-w-0 flex-col">
                <header data-slot="workspace-header" className="@container/header flex h-14 shrink-0 items-center gap-3 border-b border-border px-3 min-[900px]:px-4">
                  <MobileTrigger />
                  <h1 data-slot="workspace-title" className="shrink-0 text-base font-semibold tracking-tight">
                    {props.title}
                  </h1>
                  <div data-slot="header-spacer" className="min-w-0 flex-1" />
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
                        else panel.onOpenChange(!panel.open);
                      }}
                      className="px-3"
                    >
                      <PanelIcon aria-hidden="true" />
                      <span data-slot="panel-toggle-label" className="@max-[34rem]/header:sr-only">
                        Transkript
                      </span>
                    </Button>
                  )}
                </header>
                {/* Notifications and approvals live inside this box, so neither can reach the dock. */}
                <div data-slot="workspace-body" className="relative flex min-h-0 flex-1 flex-col overflow-hidden">
                  {children}
                  <div data-slot="toast-region" className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-col items-end">
                    {props.notice}
                  </div>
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
                defaultSize={`${String(initialWidth)}px`}
                minSize={`${String(PANEL_WIDTH.min)}px`}
                maxSize={`${String(PANEL_WIDTH.max)}px`}
                groupResizeBehavior="preserve-pixel-size"
                onResize={(size) => {
                  const width = Math.round(size.inPixels);
                  window.clearTimeout(report.current);
                  report.current = window.setTimeout(() => {
                    panel.onWidthChange(width);
                  }, 250);
                }}
              >
                <aside data-slot="transcript-panel" aria-label="Canlı transkript" className="flex h-full flex-col bg-card">
                  {panel.content}
                </aside>
              </ResizablePanel>
            )}
          </ResizablePanelGroup>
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
