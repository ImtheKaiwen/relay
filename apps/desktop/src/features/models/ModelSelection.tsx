import { Check } from "lucide-react";
import type { CatalogProvider } from "../../shared/api/contracts";
import { modelLabel } from "../../shared/format";
import { tr } from "../../shared/i18n/tr";

interface Props {
  providers: CatalogProvider[];
  selected: { providerId: string; modelId: string } | null;
  onSelect: (choice: { providerId: string; modelId: string }) => void;
  runtimeAvailable: boolean;
  /** Why the saved choice is unusable (see selectionIssue), if it is. */
  issue?: string | null;
  onAddKey?: (() => void) | undefined;
  onRefresh?: () => void;
}

/** S3 — capabilities, verification status and honest pricing note per model. */
export function ModelSelection({
  providers,
  selected,
  onSelect,
  runtimeAvailable,
  issue = null,
  onAddKey,
  onRefresh,
}: Props) {
  return (
    <section className="stack narrow" aria-labelledby="models-title">
      <div className="page-head">
        <div>
          <h2 id="models-title">{tr.models.title}</h2>
          <p className="muted">{tr.models.body}</p>
        </div>
        {onRefresh && (
          <button type="button" className="btn btn-ghost" onClick={onRefresh}>
            {tr.models.refresh}
          </button>
        )}
      </div>
      {!runtimeAvailable && <p className="alert-error">{tr.recovery.title}</p>}
      {runtimeAvailable && providers.length === 0 && <p className="caption">{tr.models.noCatalog}</p>}
      {issue && (
        <p className="alert-error" role="alert">
          {tr.models.selectionInvalid}: {tr.models.unavailable[issue] ?? issue}
        </p>
      )}
      {providers.map((provider) =>
        provider.models.map((model) => {
          const isSelected = selected?.providerId === provider.provider_id && selected.modelId === model;
          const toolCalling = provider.capabilities.tool_calling === true;
          const reason = provider.unavailable_reason
            ? (tr.models.unavailable[provider.unavailable_reason] ?? provider.unavailable_reason)
            : null;
          const price = provider.pricing?.find((p) => p.model_id === model);
          return (
            <article key={`${provider.provider_id}:${model}`} className="card model-card" aria-current={isSelected}>
              <div className="model-head">
                <div>
                  <h3>{modelLabel(model)}</h3>
                  <p className="caption">{provider.display_name}</p>
                </div>
                <span className={provider.verification === "test_only" ? "badge badge-warning" : "badge"}>
                  {tr.models.verification[provider.verification]}
                </span>
              </div>
              {/* What matters before choosing: does it cost money, can it add tasks. */}
              <ul className="model-facts">
                <li>{provider.live_limits ? tr.models.liveBadge : tr.models.freeTest}</li>
                <li>{toolCalling ? tr.models.tools : tr.models.noTools}</li>
              </ul>
              {reason && (
                <p className="note" data-testid="unavailable-reason">
                  {reason}
                </p>
              )}
              <div className="row">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!provider.selectable}
                  onClick={() => {
                    onSelect({ providerId: provider.provider_id, modelId: model });
                  }}
                >
                  {tr.models.select}
                </button>
                {provider.unavailable_reason === "KEY_MISSING" && onAddKey && (
                  <button type="button" className="btn" onClick={onAddKey}>
                    {tr.models.addKey}
                  </button>
                )}
                {isSelected && (
                  <span className="selected-mark">
                    <Check size={16} aria-hidden="true" />
                    <span>{tr.models.current}</span>
                  </span>
                )}
              </div>
              <details className="tech">
                <summary>{tr.models.technical}</summary>
                <ul className="caption">
                  <li>{model}</li>
                  <li>{provider.transport}</li>
                  {price && (
                    <li>
                      {tr.liveTest.source}: {price.retrieved_on}
                    </li>
                  )}
                  {provider.blocked_reason && <li>{provider.blocked_reason}</li>}
                </ul>
              </details>
            </article>
          );
        }),
      )}
      <p className="caption">{tr.models.pricing}</p>
    </section>
  );
}
