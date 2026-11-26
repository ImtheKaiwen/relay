import { errorText, tr } from "../../shared/i18n/tr";
import type { VoiceSession } from "./useVoiceSession";

/** What the user must know about the running session, whatever page is open. */
export function sessionAlerts(session: VoiceSession) {
  const { state, micError, sessionActive } = session;
  const error = state.lastError ?? micError;
  const limitReached = state.lastStopReason === "live_limit_reached";
  const noTools = sessionActive && state.capabilities?.tool_calling === false;
  const delegation = sessionActive && state.capabilities?.tool_mode === "responses_delegation";
  if (!error && !limitReached && !noTools && !delegation) return undefined;
  return (
    <>
      {error && (
        <p className="alert-error" role="alert">
          {errorText(micError ?? state.lastError?.code ?? "default")}
        </p>
      )}
      {limitReached && (
        <p className="note note-warning" role="status">
          {tr.liveTest.limitReached}
        </p>
      )}
      {noTools && (
        <p className="alert-error" role="alert" data-testid="no-tools-notice">
          {tr.live.noToolsNotice}
        </p>
      )}
      {delegation && (
        <p className="note" data-testid="delegation-notice">
          {tr.live.delegationNotice}
        </p>
      )}
    </>
  );
}
