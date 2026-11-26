import { type SyntheticEvent, useEffect, useRef, useState } from "react";
import {
  type CredentialStatus,
  type DesktopHostClient,
  HostError,
  isPlausibleOpenAiKey,
} from "../../shared/api/hostClient";
import { errorText, tr } from "../../shared/i18n/tr";

interface Props {
  host: DesktopHostClient;
  /** Called after a save/delete with the host's answer (vault + runtime hand-over). */
  onDone: (status: CredentialStatus) => void;
  onSkip?: () => void;
  compact?: boolean;
  /** Runtime-confirmed key state from the latest catalog (null = not known yet). */
  runtimeActive?: boolean | null;
  onRestartRuntime?: () => void;
}

/**
 * S2 — the key is held only in this uncontrolled input until it is handed to the
 * Rust host; the field is cleared immediately afterwards and the key is never
 * placed in React state, storage, logs or error messages (04 §3).
 */
export function ApiKeySetup({
  host,
  onDone,
  onSkip,
  compact = false,
  runtimeActive = null,
  onRestartRuntime,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [visible, setVisible] = useState(false);
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [syncFailed, setSyncFailed] = useState<"save" | "delete" | null>(null);
  const [pendingStart, setPendingStart] = useState(false);

  useEffect(() => {
    let alive = true;
    host
      .credentialStatus()
      .then((status) => {
        if (alive) setConfigured(status.configured);
      })
      .catch(() => {
        if (alive) setError("CREDENTIAL_STORE_UNAVAILABLE");
      });
    return () => {
      alive = false;
    };
  }, [host]);

  const submit = async (event: SyntheticEvent) => {
    event.preventDefault();
    const input = inputRef.current;
    if (!input) return;
    const secret = input.value.trim();
    if (!isPlausibleOpenAiKey(secret)) {
      setError("KEY_FORMAT_INVALID");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const status = await host.saveCredential(secret);
      setConfigured(status.configured);
      setSyncFailed(status.runtime === "failed" ? "save" : null);
      setPendingStart(status.runtime === "pending_start");
      input.value = "";
      setVisible(false);
      onDone(status);
    } catch (caught) {
      setError(caught instanceof HostError ? caught.code : "CREDENTIAL_STORE_UNAVAILABLE");
    } finally {
      input.value = "";
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      const status = await host.deleteCredential();
      setConfigured(status.configured);
      setSyncFailed(status.runtime === "failed" ? "delete" : null);
      setPendingStart(false);
      onDone(status);
    } catch {
      setError("CREDENTIAL_STORE_UNAVAILABLE");
    } finally {
      setBusy(false);
    }
  };

  // Inside Settings this is a sub-section of "model and key", not another page title.
  const Heading = compact ? "h3" : "h2";

  return (
    <section className={compact ? "stack" : "stack narrow card card-page"} aria-labelledby="api-key-title">
      <Heading id="api-key-title">{tr.apiKey.title}</Heading>
      <p className="muted">{tr.apiKey.body}</p>
      <p className="caption">{tr.apiKey.privacy}</p>
      <p role="status" data-testid="key-status">
        {configured === null
          ? "…"
          : !configured
            ? tr.apiKey.notConfigured
            : syncFailed === "save"
              ? tr.apiKey.syncFailed
              : runtimeActive === true
                ? tr.apiKey.active
                : pendingStart
                  ? tr.apiKey.pendingStart
                  : runtimeActive === false
                    ? tr.apiKey.notActiveYet
                    : tr.apiKey.configured}
      </p>
      {syncFailed && (
        <div className="stack">
          <p className="alert-error" role="alert">
            {syncFailed === "delete" ? tr.apiKey.removedSyncFailed : tr.apiKey.syncFailed}
          </p>
          {onRestartRuntime && (
            <div>
              <button type="button" className="btn" onClick={onRestartRuntime}>
                {tr.apiKey.restartRuntime}
              </button>
            </div>
          )}
        </div>
      )}
      <form className="stack" onSubmit={(e) => void submit(e)}>
        <div className="row" style={{ flexWrap: "nowrap" }}>
          <input
            ref={inputRef}
            className="input"
            type={visible ? "text" : "password"}
            name="relay-openai-key"
            aria-label={tr.apiKey.title}
            placeholder={tr.apiKey.placeholder}
            autoComplete="off"
            spellCheck={false}
            autoCorrect="off"
            autoCapitalize="off"
            maxLength={256}
          />
          <button
            type="button"
            className="btn"
            onClick={() => {
              setVisible((v) => !v);
            }}
          >
            {visible ? tr.apiKey.hide : tr.apiKey.show}
          </button>
        </div>
        <p className="caption">{tr.apiKey.validationNote}</p>
        {error && (
          <p className="alert-error" role="alert">
            {errorText(error)}
          </p>
        )}
        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {tr.common.save}
          </button>
          {configured && (
            <button type="button" className="btn btn-danger" disabled={busy} onClick={() => void remove()}>
              {tr.apiKey.delete}
            </button>
          )}
          {onSkip && (
            <button type="button" className="btn btn-ghost" onClick={onSkip}>
              {configured ? tr.common.next : tr.apiKey.skipWithFake}
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
