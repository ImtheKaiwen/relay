import { ActivityList } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import type { ToolActivity } from "./sessionReducer";

/** Agent activity exactly as the runtime reports it, in the words a person would use. */
export function ToolActivityList({ tools }: { tools: ToolActivity[] }) {
  return (
    <ActivityList
      label={tr.live.tools}
      empty={tr.live.noActivity}
      emptyHint={tr.live.noActivityHint}
      items={tools.map((tool) => ({
        id: tool.callId,
        name: tool.toolName,
        title: tr.approval.actions[tool.toolName] ?? tool.toolName,
        subject: typeof tool.target.title === "string" ? tool.target.title : null,
        status: tool.status,
        statusText: tr.live.toolStatus[tool.status],
        error: tool.errorCode,
        steps: tool.stages.map((stage) => tr.live.toolStage[stage] ?? stage),
      }))}
    />
  );
}
