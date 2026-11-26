import type { RuntimeController } from "../../app/useRuntime";
import { LiveSessionView } from "./LiveSessionView";
import { type SelectedModel, useVoiceSession } from "./useVoiceSession";

interface Props {
  runtime: RuntimeController;
  model: SelectedModel;
  onOpenSettings?: () => void;
}

/** S4 — live screen: behaviour (useVoiceSession) composed with presentation (LiveSessionView). */
export function LiveSession({ runtime, model, onOpenSettings }: Props) {
  const session = useVoiceSession(runtime, model);
  return (
    <LiveSessionView
      session={session}
      model={model}
      connectionOpen={runtime.state.connection === "open"}
      onOpenSettings={onOpenSettings}
    />
  );
}
