import type { RuntimeController } from "../../app/useRuntime";
import { ApprovalCard } from "../approvals/ApprovalCard";
import { SessionDock } from "./SessionDock";
import { type SelectedModel, useVoiceSession } from "./useVoiceSession";

interface Props {
  runtime: RuntimeController;
  model: SelectedModel;
}

/**
 * The voice behaviour with its two always-present views (approvals and dock), without the app
 * frame. The app composes the same pieces in Shell; tests use this to check them together.
 */
export function LiveSession({ runtime, model }: Props) {
  const session = useVoiceSession(runtime, model);
  return (
    <>
      {session.state.approvals.map((approval) => (
        <ApprovalCard key={approval.approval_id} approval={approval} onDecide={session.decide} />
      ))}
      <SessionDock session={session} model={model} connectionOpen={runtime.state.connection === "open"} />
    </>
  );
}
