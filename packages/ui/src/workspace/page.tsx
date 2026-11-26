import { createContext, type ReactNode, useContext, useState } from "react";
import { cn } from "../lib/utils";
import { PAGE_IDS, PAGES, type PageId } from "./pages";

const ActiveContext = createContext(true);

/** False while the surrounding page is hidden: stop render loops (e.g. the future 3D scene). */
export function useWorkspaceActive(): boolean {
  return useContext(ActiveContext);
}

/**
 * Shows the active page. Pages are rendered only when active, except `keepAlive` ones, which are
 * mounted on first visit and then only hidden.
 */
export function WorkspacePages({
  page,
  render,
  override,
}: {
  page: PageId;
  render: Record<PageId, () => ReactNode>;
  /** A sub-screen (model choice, key setup) shown instead of the page. */
  override?: ReactNode;
}) {
  const [visited, setVisited] = useState<ReadonlySet<PageId>>(() => new Set([page]));
  if (!visited.has(page)) setVisited(new Set([...visited, page]));

  return (
    <>
      {PAGE_IDS.map((id) => {
        const active = !override && id === page;
        if (!active && !(PAGES[id].keepAlive && visited.has(id))) return null;
        return (
          <ActiveContext.Provider key={id} value={active}>
            <section data-slot="workspace-page" data-page={id} aria-label={PAGES[id].title} hidden={!active} className="min-h-0 flex-1 overflow-auto">
              {render[id]()}
            </section>
          </ActiveContext.Provider>
        );
      })}
      {override && (
        <section data-slot="workspace-page" data-page="sub" className="min-h-0 flex-1 overflow-auto">
          {override}
        </section>
      )}
    </>
  );
}

/** Heading line and content width of a list-like page. */
export function PageBody({
  description,
  actions,
  className,
  children,
}: {
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div data-slot="page-body" className={cn("mx-auto flex min-h-full w-full max-w-4xl flex-col gap-4 p-4 min-[900px]:p-6", className)}>
      {(description ?? actions) && (
        <div data-slot="page-intro" className="flex flex-wrap items-center justify-between gap-3">
          <p data-slot="page-description" className="max-w-xl text-sm text-muted-foreground">
            {description}
          </p>
          {actions}
        </div>
      )}
      {children}
    </div>
  );
}
