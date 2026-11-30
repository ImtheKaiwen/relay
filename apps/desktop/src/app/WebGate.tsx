import { BrandTile, Button } from "@relay/ui";
import { type SyntheticEvent, useCallback, useMemo, useRef, useState } from "react";
import { loadToken, signIn, storeToken, WebHostClient } from "../shared/api/webHostClient";
import { tr } from "../shared/i18n/tr";
import { App } from "./App";

/** Web build only: access control in front of the application. */
export function WebGate() {
  const [token, setToken] = useState(loadToken);
  const signedOut = useCallback(() => {
    setToken(null);
  }, []);
  const host = useMemo(() => (token ? new WebHostClient(token, signedOut) : null), [token, signedOut]);
  if (host) return <App host={host} />;
  return (
    <SignIn
      onToken={(next) => {
        storeToken(next);
        setToken(next);
      }}
    />
  );
}

function SignIn({ onToken }: { onToken: (token: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: SyntheticEvent) => {
    event.preventDefault();
    const code = input.current?.value.trim() ?? "";
    if (!code) return;
    setBusy(true);
    setError(null);
    const result = await signIn(code);
    setBusy(false);
    if (input.current) input.current.value = "";
    if ("token" in result) onToken(result.token);
    else setError(tr.web.errors[result.error]);
  };

  return (
    <main className="onboarding">
      <div className="onboarding-brand" aria-hidden="true">
        <BrandTile />
        <span>Relay</span>
      </div>
      <section className="onboarding-card web-sign-in" aria-labelledby="sign-in-title">
        <div className="onboarding-body">
          <h1 id="sign-in-title">{tr.web.title}</h1>
          <p className="onboarding-lead">{tr.web.body}</p>
        </div>
        <form className="stack" onSubmit={(event) => void submit(event)}>
          <label className="field">
            <span className="field-label">{tr.web.code}</span>
            <input ref={input} className="input" type="password" autoComplete="current-password" maxLength={200} />
          </label>
          {error && (
            <p className="alert-error" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" size="lg" disabled={busy}>
            {tr.web.submit}
          </Button>
        </form>
        <p className="caption">{tr.web.privacy}</p>
      </section>
    </main>
  );
}
