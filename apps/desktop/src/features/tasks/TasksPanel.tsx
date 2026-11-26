import { TaskList } from "@relay/ui";
import type { TaskItem } from "../../shared/api/contracts";
import { formatWhen } from "../../shared/format";
import { tr } from "../../shared/i18n/tr";

/** Tasks exactly as stored: the list comes from the runtime's SQLite snapshot. Read only. */
export function TasksPanel({ tasks }: { tasks: TaskItem[] }) {
  return (
    <TaskList
      label={tr.live.tasks}
      empty={tr.live.noTasks}
      emptyHint={tr.live.noTasksHint}
      note={tr.live.tasksNote}
      items={tasks.map((task) => ({
        id: task.task_id,
        title: task.title,
        done: task.status === "done",
        due: formatWhen(task.due_at),
        added: formatWhen(task.created_at),
      }))}
    />
  );
}
