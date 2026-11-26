import type { TaskView } from "@relay/ui";
import type { TaskItem } from "../../shared/api/contracts";
import { formatWhen } from "../../shared/format";

/** Tasks exactly as stored: the list comes from the runtime's SQLite snapshot. Read only. */
export function taskViews(tasks: TaskItem[]): TaskView[] {
  return tasks.map((task) => ({
    id: task.task_id,
    title: task.title,
    done: task.status === "done",
    due: formatWhen(task.due_at),
    added: formatWhen(task.created_at),
  }));
}
