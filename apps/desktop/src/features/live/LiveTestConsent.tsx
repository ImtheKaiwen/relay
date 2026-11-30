import { useId, useState } from "react";
import type { CatalogProvider, LiveConsent, ModelPricing } from "../../shared/api/contracts";
import { tr } from "../../shared/i18n/tr";

interface Props {
  provider: CatalogProvider;
  modelId: string;
  disabled: boolean;
  onStart: (consent: LiveConsent) => void;
  /** The web backend counts paid sessions per day, the desktop app per run. */
  daily?: boolean | undefined;
}

const DURATIONS = [15, 30, 60, 90, 120] as const;

export function estimateUsd(pricing: ModelPricing | undefined, seconds: number): number | null {
  if (!pricing || pricing.estimate_usd_per_minute === null) return null;
  return Math.round(pricing.estimate_usd_per_minute * (seconds / 60) * 10000) / 10000;
}

function usd(value: number): string {
  return `$${value.toFixed(value < 1 ? 4 : 2)}`;
}

/**
 * Paid live test gate (WP-02 §9): model, capabilities, source-dated prices, an
 * estimate only when the provider bills by duration, a hard duration limit and an
 * explicit acknowledgement. The estimate is never presented as a billing guarantee.
 */
export function LiveTestConsent({ provider, modelId, disabled, onStart, daily = false }: Props) {
  const limits = provider.live_limits;
  const pricing = provider.pricing?.find((p) => p.model_id === modelId);
  const [seconds, setSeconds] = useState<number>(limits?.default_max_duration_s ?? 60);
  const [acknowledged, setAcknowledged] = useState(false);
  const ackId = useId();
  if (!limits) return null;

  const allowed = DURATIONS.filter((d) => d >= limits.min_max_duration_s && d <= limits.max_duration_s);
  const estimate = estimateUsd(pricing, seconds);
  const overThreshold = estimate !== null && estimate > limits.warn_threshold_usd;
  const caps = provider.capabilities;
  const exhausted = limits.remaining_live_sessions === 0;

  return (
    <section className="card stack" aria-labelledby="live-test-title" data-testid="live-test-consent">
      <h3 id="live-test-title" style={{ margin: 0 }}>
        {tr.liveTest.title}
      </h3>
      <div className="row">
        <strong>{provider.display_name}</strong>
        <code className="caption">{modelId}</code>
        <span className="badge">{tr.models.verification[provider.verification]}</span>
      </div>
      <ul className="caption" style={{ margin: 0, paddingLeft: "1.2rem" }}>
        <li>{caps.tool_calling === true ? tr.liveTest.tools : tr.models.noTools}</li>
        <li>{caps.transcripts === true ? tr.liveTest.transcripts : tr.liveTest.noTranscripts}</li>
        <li>{tr.liveTest.audioNote}</li>
      </ul>

      <div className="stack" aria-label={tr.liveTest.pricesTitle}>
        <strong className="caption">{tr.liveTest.pricesTitle}</strong>
        {pricing ? (
          <>
            <ul className="caption" style={{ margin: 0, paddingLeft: "1.2rem" }}>
              {pricing.items.map((item) => (
                <li key={item.label}>
                  {tr.liveTest.priceLabels[item.label]}: {usd(item.usd)}
                </li>
              ))}
            </ul>
            <span className="caption">
              {tr.liveTest.source}: {pricing.source_url} ({pricing.retrieved_on})
            </span>
            {pricing.notes.includes("model_marked_deprecated_by_provider") && (
              <span className="caption">{tr.liveTest.deprecated}</span>
            )}
          </>
        ) : (
          <span className="caption">{tr.liveTest.noPrice}</span>
        )}
      </div>

      {pricing?.notes.includes("backend_tokens_billed_separately") && (
        <p className="caption" data-testid="backend-cost-notice">
          {tr.liveTest.backendCost}
        </p>
      )}

      <label className="stack caption">
        {tr.liveTest.duration}
        <select
          className="input"
          value={seconds}
          disabled={disabled}
          onChange={(e) => {
            setSeconds(Number(e.target.value));
          }}
        >
          {allowed.map((d) => (
            <option key={d} value={d}>
              {d} sn
            </option>
          ))}
        </select>
      </label>

      <p className="caption" data-testid="live-estimate">
        {estimate === null
          ? tr.liveTest.noEstimate
          : `${tr.liveTest.estimate}: ~${usd(estimate)} (${seconds} sn)`}
      </p>
      {overThreshold && (
        <p className="alert-error" role="alert">
          {tr.liveTest.overThreshold(usd(limits.warn_threshold_usd))}
        </p>
      )}
      <p className="caption">{tr.liveTest.disclaimer(usd(limits.warn_threshold_usd))}</p>
      <p className="caption">
        {(daily ? tr.liveTest.remainingToday : tr.liveTest.remaining)(
          limits.remaining_live_sessions,
          limits.max_live_sessions_per_run,
        )}
      </p>

      <label className="row caption" htmlFor={ackId}>
        <input
          id={ackId}
          type="checkbox"
          checked={acknowledged}
          disabled={disabled || exhausted}
          onChange={(e) => {
            setAcknowledged(e.target.checked);
          }}
        />
        {tr.liveTest.acknowledge}
      </label>
      <div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={disabled || exhausted || !acknowledged || !provider.selectable}
          onClick={() => {
            onStart({ notice_version: limits.notice_version, max_duration_s: seconds });
            setAcknowledged(false);
          }}
        >
          {tr.liveTest.start(seconds)}
        </button>
      </div>
    </section>
  );
}
