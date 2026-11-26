import { Check, Circle, CircleCheck, CircleDashed, Clock, TriangleAlert, X } from "lucide-react";
import { type ComponentProps, useEffect, useRef } from "react";
import { cn } from "../lib/utils";

/* Presentation of tasks, agent activity, transcript and the approval frame. State is told by icon,
   shape and words; colour appears only on failures. Data and rules stay with the caller. */

export interface TaskView {
  id: string;
  title: string;
  done: boolean;
  due?: string | null;
}

export function TaskList({ label, items, empty }: { label: string; items: TaskView[]; empty: string }) {
  return (
    <section data-slot="tasks" aria-label={label}>
      {items.length === 0 ? (
        <p data-slot="empty" className="text-sm text-muted-foreground">
          {empty}
        </p>
      ) : (
        <ul data-slot="task-list" className="list-none p-0">
          {items.map((task) => (
            <li key={task.id} className="flex items-start gap-2 border-b border-border py-2 text-sm">
              {task.done ? (
                <CircleCheck className="mt-0.5 size-4 shrink-0" aria-label="Tamamlandı" />
              ) : (
                <Circle className="mt-0.5 size-4 shrink-0 text-subtle-foreground" aria-label="Açık" />
              )}
              <span>
                {task.title}
                {task.due && <span className="text-subtle-foreground"> · {task.due}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const ACTIVITY_ICON = {
  proposed: CircleDashed,
  awaiting_approval: Clock,
  succeeded: Check,
  denied: X,
  failed: TriangleAlert,
} as const;

export interface ActivityView {
  id: string;
  name: string;
  status: keyof typeof ACTIVITY_ICON;
  statusText: string;
  error?: string | null;
  trace?: string;
}

export function ActivityList({ label, items, empty }: { label: string; items: ActivityView[]; empty: string }) {
  if (items.length === 0) {
    return (
      <p data-slot="empty" className="text-sm text-muted-foreground">
        {empty}
      </p>
    );
  }
  return (
    <ul data-slot="activity" aria-label={label} className="list-none p-0">
      {items.map((item) => {
        const Icon = ACTIVITY_ICON[item.status];
        return (
          <li key={item.id} data-status={item.status} className="flex items-start gap-2 border-b border-border py-2 text-sm">
            <Icon
              className={cn("mt-0.5 size-4 shrink-0", item.status === "failed" && "text-destructive")}
              aria-hidden="true"
            />
            <div data-slot="activity-body" className="min-w-0">
              <div data-slot="activity-head">
                <code className="text-xs text-subtle-foreground">{item.name}</code> <span>{item.statusText}</span>
                {item.error && <span className="text-xs text-destructive"> · {item.error}</span>}
              </div>
              {item.trace && (
                <span data-testid="tool-stages" className="text-xs text-subtle-foreground">
                  {item.trace}
                </span>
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
export function Transcript({ label, lines, empty }: { label: string; lines: LineView[]; empty: string }) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  useEffect(() => {
    const element = box.current;
    if (element && follow.current) element.scrollTop = element.scrollHeight;
  }, [lines]);

  return (
    <section data-slot="transcript" aria-label={label}>
      <div
        ref={box}
        data-slot="transcript-lines"
        className="flex max-h-[22rem] flex-col gap-2 overflow-auto"
        aria-live="polite"
        onScroll={(event) => {
          const el = event.currentTarget;
          follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
        }}
      >
        {lines.length === 0 && (
          <p data-slot="empty" className="text-sm text-muted-foreground">
            {empty}
          </p>
        )}
        {lines.map((line) => (
          <div
            key={line.id}
            data-slot="line"
            data-speaker={line.speaker}
            data-final={line.final}
            className={cn(
              "max-w-[92%] rounded-md px-3 py-2 text-sm",
              line.speaker === "user" ? "self-end border border-border" : "self-start bg-elevated",
              !line.final && "text-muted-foreground italic",
            )}
          >
            <strong>{line.speakerLabel}</strong> {line.text}
          </div>
        ))}
      </div>
    </section>
  );
}

/** The one-time approval: the strongest contrast on the screen, without colour. */
export function ApprovalFrame({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      data-slot="approval"
      className={cn("flex flex-col gap-3 rounded-lg border-2 border-foreground bg-elevated p-4 text-sm shadow-lg", className)}
      {...props}
    />
  );
}
