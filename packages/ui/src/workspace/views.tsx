import type { ReactNode } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/tabs";
import { TaskList, type TaskView, Transcript, type LineView } from "../dashboard/lists";
import { PageBody } from "./page";

/** Full-width, read-only task page. The filter is local; nothing here changes a task. */
export function TasksView({ tasks, note }: { tasks: TaskView[]; note: string }) {
  const open = tasks.filter((task) => !task.done);
  const done = tasks.filter((task) => task.done);
  const filters = [
    { id: "all", label: "Tümü", items: tasks, empty: "Görev yok." },
    { id: "open", label: "Açık", items: open, empty: "Açık görev yok." },
    { id: "done", label: "Tamamlanan", items: done, empty: "Tamamlanan görev yok." },
  ];
  return (
    <PageBody description={note}>
      <Tabs defaultValue="all" className="flex flex-col gap-4">
        <TabsList aria-label="Görev süzgeci">
          {filters.map((filter) => (
            <TabsTrigger key={filter.id} value={filter.id} className="flex-none px-4">
              {filter.label}
              <span data-slot="tab-count" className="min-w-5 rounded-full bg-elevated px-1.5 text-center text-xs leading-5 font-medium tabular-nums">
                {filter.items.length}
              </span>
            </TabsTrigger>
          ))}
        </TabsList>
        {filters.map((filter) => (
          <TabsContent key={filter.id} value={filter.id}>
            <TaskList label={filter.label} items={filter.items} empty={filter.empty} emptyHint="“Su içmeyi yapılacaklarıma ekle” demeyi deneyin." />
          </TabsContent>
        ))}
      </Tabs>
    </PageBody>
  );
}

/** The transcript with its optional input, either as a page or inside the side panel. */
export function ConversationView({
  label,
  lines,
  empty,
  emptyHint,
  note,
  composer,
  footer,
  variant,
}: {
  label: string;
  lines: LineView[];
  empty: string;
  emptyHint: string;
  note: string;
  composer?: ReactNode;
  footer?: ReactNode;
  variant: "page" | "panel";
}) {
  const body = (
    <>
      {variant === "panel" && (
        <h2 data-slot="panel-title" className="flex h-14 shrink-0 items-center border-b border-border px-5 text-sm font-semibold tracking-tight">
          Canlı transkript
        </h2>
      )}
      <div data-slot="conversation-lines" className={variant === "panel" ? "flex min-h-0 flex-1 flex-col pl-5 pr-2" : "flex min-h-0 flex-1 flex-col"}>
        <Transcript label={label} lines={lines} empty={empty} emptyHint={emptyHint} />
      </div>
      <div data-slot="conversation-footer" className={variant === "panel" ? "flex shrink-0 flex-col gap-2.5 border-t border-border px-4 pt-4 pb-3" : "flex shrink-0 flex-col gap-2.5"}>
        {composer}
        <p data-slot="conversation-note" className="px-1 text-[0.6875rem] leading-4 text-subtle-foreground">
          {note}
        </p>
        {footer}
      </div>
    </>
  );
  if (variant === "panel") return <div data-slot="conversation" className="flex h-full min-h-0 flex-col">{body}</div>;
  return (
    <PageBody className="h-full min-h-72">
      <div data-slot="conversation" className="flex min-h-0 flex-1 flex-col gap-3">
        {body}
      </div>
    </PageBody>
  );
}
