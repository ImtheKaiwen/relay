import { Check, Clock, ListTodo, type LucideIcon, MessagesSquare, TriangleAlert, Waypoints, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { cn } from "../lib/utils";

/* Presentation of tasks, agent activity and transcript. State is told by icon,
   shape and words; colour appears only on failures. Data and rules stay with the caller. Nothing
   in the task list looks like a control: it cannot edit, complete or delete anything. */

function Empty({ icon: Icon, title, hint }: { icon: LucideIcon; title: string; hint?: string | undefined }) {
  return (
    <div data-slot="empty" className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <span data-slot="empty-icon" className="grid size-11 place-items-center rounded-full bg-elevated text-muted-foreground">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <p data-slot="empty-title" className="text-sm font-semibold text-foreground">
        {title}
      </p>
      {hint && (
        <p data-slot="empty-hint" className="max-w-64 text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}

export interface TaskView {
  id: string;
  title: string;
  done: boolean;
  /** Already formatted for people. */
  due?: string | null;
  added?: string | null;
}

export function TaskList({
  label,
  items,
  empty,
  emptyHint,
  note,
}: {
  label: string;
  items: TaskView[];
  empty: string;
  emptyHint?: string;
  note?: string;
}) {
  return (
    <section data-slot="tasks" aria-label={label}>
      {items.length === 0 ? (
        <Empty icon={ListTodo} title={empty} hint={emptyHint} />
      ) : (
        <>
          <ul data-slot="task-list" className="flex list-none flex-col gap-1.5 p-0">
            {items.map((task) => (
              <li key={task.id} data-slot="task" data-done={task.done} className="rounded-lg bg-elevated px-3 py-2.5">
                <p data-slot="task-title" className={cn("text-[0.9375rem] font-medium break-words", task.done && "text-muted-foreground line-through")}>
                  {task.title}
                </p>
                <p data-slot="task-meta" className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
                  <span data-slot="task-state" className="inline-flex items-center gap-1 font-medium">
                    {task.done && <Check className="size-3.5" aria-hidden="true" />}
                    {task.done ? "Tamamlandı" : "Açık"}
                  </span>
                  {task.due && <span data-slot="task-due">Son tarih: {task.due}</span>}
                  {task.added && <span data-slot="task-added">Eklendi: {task.added}</span>}
                </p>
              </li>
            ))}
          </ul>
          {note && (
            <p data-slot="task-note" className="mt-3 text-xs text-subtle-foreground">
              {note}
            </p>
          )}
        </>
      )}
    </section>
  );
}

const ACTIVITY_ICON = {
  proposed: Waypoints,
  awaiting_approval: Clock,
  succeeded: Check,
  denied: X,
  failed: TriangleAlert,
} as const;

export interface ActivityView {
  id: string;
  /** Technical tool name; kept as a tooltip. */
  name: string;
  title: string;
  subject?: string | null;
  status: keyof typeof ACTIVITY_ICON;
  statusText: string;
  error?: string | null;
  steps?: string[];
}

export function ActivityList({
  label,
  items,
  empty,
  emptyHint,
}: {
  label: string;
  items: ActivityView[];
  empty: string;
  emptyHint?: string;
}) {
  if (items.length === 0) return <Empty icon={Waypoints} title={empty} hint={emptyHint} />;
  return (
    <ul data-slot="activity" aria-label={label} className="flex list-none flex-col gap-4 p-0">
      {items.map((item) => {
        const Icon = ACTIVITY_ICON[item.status];
        return (
          <li key={item.id} data-slot="activity-item" data-status={item.status} className="flex items-start gap-3">
            <span
              data-slot="activity-icon"
              className={cn(
                "grid size-8 shrink-0 place-items-center rounded-full border",
                item.status === "succeeded" ? "border-primary bg-primary text-primary-foreground" : "border-input",
                item.status === "failed" && "border-destructive text-destructive",
              )}
            >
              <Icon className="size-4" aria-hidden="true" />
            </span>
            <div data-slot="activity-body" className="min-w-0 flex-1">
              <p data-slot="activity-title" title={item.name} className="text-sm font-semibold">
                {item.title}
              </p>
              {item.subject && (
                <p data-slot="activity-subject" className="text-sm break-words">
                  {item.subject}
                </p>
              )}
              <p data-slot="activity-status" className={cn("text-xs text-muted-foreground", item.status === "failed" && "text-destructive")}>
                {item.statusText}
                {item.error && ` (${item.error})`}
              </p>
              {item.steps && item.steps.length > 0 && (
                <ol data-slot="activity-steps" data-testid="tool-stages" className="mt-2 list-none border-l border-border pl-3 text-xs text-subtle-foreground">
                  {item.steps.map((step, index) => (
                    <li key={`${String(index)}-${step}`} data-slot="activity-step" className="py-0.5">
                      {step}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export interface LineView {
  id: string | number;
  speaker: "user" | "assistant";
  speakerLabel: string;
  text: string;
  final: boolean;
}

/**
 * Conversation layout (after ElevenLabs UI's conversation/message, MIT). Follows the newest line
 * unless the reader has scrolled up.
 */
export function Transcript({
  label,
  lines,
  empty,
  emptyHint,
}: {
  label: string;
  lines: LineView[];
  empty: string;
  emptyHint?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const lastTop = useRef(0);

  useEffect(() => {
    const element = box.current;
    if (element && follow.current) element.scrollTop = element.scrollHeight;
  }, [lines]);

  return (
    <section data-slot="transcript" aria-label={label} className="flex min-h-0 flex-1 flex-col">
      <div
        ref={box}
        data-slot="transcript-lines"
        // No scroll anchoring: when the oldest line is dropped the browser would move the position
        // up by itself, which would look like the reader scrolling away from the newest line.
        className="flex min-h-0 flex-1 flex-col overflow-auto py-4 pr-3 [overflow-anchor:none] [scrollbar-color:var(--border)_transparent] [scrollbar-width:thin]"
        aria-live="polite"
        onScroll={(event) => {
          const el = event.currentTarget;
          // Only a reader moving UP stops the following. The event of our own scroll can arrive after
          // the next line has already made the list taller; that must not count as leaving the end.
          if (el.scrollHeight - el.scrollTop - el.clientHeight < 24) follow.current = true;
          else if (el.scrollTop < lastTop.current) follow.current = false;
          lastTop.current = el.scrollTop;
        }}
      >
        {lines.length === 0 && <Empty icon={MessagesSquare} title={empty} hint={emptyHint} />}
        {lines.map((line, index) => (
          <div
            key={line.id}
            data-slot="line"
            data-speaker={line.speaker}
            data-final={line.final}
            className={cn(
              "flex max-w-[86%] shrink-0 flex-col gap-1.5",
              line.speaker === "user" ? "items-end self-end" : "items-start self-start",
              // A change of speaker gets more air than a continuation by the same one.
              index > 0 && (lines[index - 1]?.speaker === line.speaker ? "mt-2" : "mt-5"),
            )}
          >
            <strong data-slot="line-speaker" className="px-1 text-xs leading-none font-medium text-subtle-foreground">
              {line.speakerLabel}
            </strong>
            <span
              data-slot="line-text"
              className={cn(
                "rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed break-words",
                line.speaker === "user" ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md bg-elevated",
                !line.final && "border border-dashed border-input bg-transparent text-muted-foreground italic",
              )}
            >
              {line.text}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
