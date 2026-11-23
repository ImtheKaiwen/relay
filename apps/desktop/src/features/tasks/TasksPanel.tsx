import type { TaskItem } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

export function TasksPanel({ tasks }: { tasks: TaskItem[] }) {
  return (
    <section className="card stack" aria-labelledby="tasks-title">
      <strong id="tasks-title">{tr.live.tasks}</strong>
      {tasks.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>
          {tr.live.noTasks}
        </p>
      ) : (
        <ul style={{ margin: 0, paddingLeft: "1.2rem" }}>
          {tasks.map((task) => (
            <li key={task.task_id}>
              {task.title}
              {task.due_at && <span className="caption"> · {task.due_at}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
