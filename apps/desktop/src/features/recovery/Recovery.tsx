import { tr } from "../../shared/i18n/tr";

interface Props {
  authFailed: boolean;
  lastErrorCode: string | null;
  onRetry: () => void;
}

/** S7 — runtime unavailable / local auth failed. Never shows raw tracebacks. */
export function Recovery({ authFailed, lastErrorCode, onRetry }: Props) {
  return (
    <section className="card stack narrow" role="alert" aria-labelledby="recovery-title">
      <h2 id="recovery-title">{tr.recovery.title}</h2>
      <p>{authFailed ? tr.recovery.authFailed : tr.recovery.body}</p>
      {lastErrorCode && <p className="caption">Kod: {lastErrorCode}</p>}
      <div>
        <button type="button" className="btn btn-primary" onClick={onRetry}>
          {tr.common.retry}
        </button>
      </div>
    </section>
  );
}
