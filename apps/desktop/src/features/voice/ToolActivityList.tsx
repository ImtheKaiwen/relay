import { ActivityList } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import type { ToolActivity } from "./sessionReducer";

/** Agent activity exactly as the runtime reports it. */
export function ToolActivityList({ tools }: { tools: ToolActivity[] }) {
  return (
    <ActivityList
      label={tr.live.tools}
      empty={tr.live.noActivity}
      items={tools.map((tool) => ({
        id: tool.callId,
        name: tool.toolName,
        status: tool.status,
        statusText: tr.live.toolStatus[tool.status],
        error: tool.errorCode,
        trace: tool.stages.map((stage) => tr.live.toolStage[stage] ?? stage).join(" → "),
      }))}
    />
  );
}
