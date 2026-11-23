import type { CatalogProvider } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

interface Props {
  providers: CatalogProvider[];
  selected: { providerId: string; modelId: string } | null;
  onSelect: (choice: { providerId: string; modelId: string }) => void;
  runtimeAvailable: boolean;
}

/** S3 — capabilities, verification status and honest pricing note per model. */
export function ModelSelection({ providers, selected, onSelect, runtimeAvailable }: Props) {
  return (
    <section className="stack narrow" aria-labelledby="models-title">
      <h2 id="models-title">{tr.models.title}</h2>
      <p className="muted">{tr.models.body}</p>
      <p className="caption">{tr.models.pricing}</p>
      {!runtimeAvailable && <p className="alert-error">{tr.recovery.title}</p>}
      {providers.map((provider) =>
        provider.models.map((model) => {
          const isSelected = selected?.providerId === provider.provider_id && selected.modelId === model;
          const toolCalling = provider.capabilities.tool_calling === true;
          const reason = provider.unavailable_reason
            ? (tr.models.unavailable[provider.unavailable_reason] ?? provider.unavailable_reason)
            : null;
          return (
            <article key={`${provider.provider_id}:${model}`} className="card stack" aria-current={isSelected}>
              <div className="row">
                <strong>{provider.display_name}</strong>
                <code className="caption">{model}</code>
                <span className={provider.verification === "test_only" ? "badge badge-warning" : "badge"}>
                  {tr.models.verification[provider.verification]}
                </span>
              </div>
              <ul className="caption" style={{ margin: 0, paddingLeft: "1.2rem" }}>
                <li>{provider.transport}</li>
                {!toolCalling && <li>{tr.models.noTools}</li>}
                {provider.live_limits && <li>{tr.models.liveBadge}</li>}
                {provider.pricing?.some((p) => p.model_id === model) && (
                  <li>
                    {tr.liveTest.source}: {provider.pricing.find((p) => p.model_id === model)?.retrieved_on}
                  </li>
                )}
                {provider.blocked_reason && <li>{provider.blocked_reason}</li>}
              </ul>
              {reason && <p className="caption">{reason}</p>}
              <div>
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
              </div>
            </article>
          );
        }),
      )}
    </section>
  );
}
