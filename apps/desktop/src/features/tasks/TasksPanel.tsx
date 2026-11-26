import { TaskList } from "@relay/ui";
import type { TaskItem } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

/** Tasks exactly as stored: the list comes from the runtime's SQLite snapshot. */
export function TasksPanel({ tasks }: { tasks: TaskItem[] }) {
  return (
    <TaskList
      label={tr.live.tasks}
      empty={tr.live.noTasks}
      items={tasks.map((task) => ({
        id: task.task_id,
        title: task.title,
        done: task.status === "done",
        due: task.due_at,
      }))}
    />
  );
}
