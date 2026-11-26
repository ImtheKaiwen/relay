import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CatalogProvider } from "../../shared/api/contracts";
import { decodeEvent } from "../../shared/api/contracts";
import { estimateUsd, LiveTestConsent } from "./LiveTestConsent";

const limits = {
  notice_version: "live-cost-v2",
  default_max_duration_s: 60,
  min_max_duration_s: 15,
  max_duration_s: 120,
  warn_threshold_usd: 0.2,
  max_live_sessions_per_run: 3,
  remaining_live_sessions: 3,
};

const source = "https://developers.openai.com/api/docs/pricing";

const gptLive: CatalogProvider = {
  provider_id: "openai-gpt-live-gateway",
  display_name: "OpenAI GPT-Live (Gateway)",
  models: ["gpt-live-1"],
  capabilities: { tool_calling: false, transcripts: true },
  verification: "not_verified",
  requires_api_key: true,
  blocked_reason: null,
  pricing: [
    {
      model_id: "gpt-live-1",
      currency: "USD",
      billing: "per_duration",
      items: [{ label: "active_session_per_minute", usd: 0.05 }],
      estimate_usd_per_minute: 0.05,
      source_url: source,
      retrieved_on: "2026-11-23",
      notes: ["billed_per_second"],
    },
  ],
  selectable: true,
  unavailable_reason: null,
  live_limits: limits,
};

const realtime: CatalogProvider = {
  ...gptLive,
  provider_id: "openai-realtime-gateway",
  display_name: "OpenAI Realtime (Gateway)",
  models: ["gpt-realtime"],
  capabilities: { tool_calling: true, transcripts: true },
  pricing: [
    {
      model_id: "gpt-realtime",
      currency: "USD",
      billing: "per_token",
      items: [
        { label: "audio_input_per_1m_tokens", usd: 32 },
        { label: "audio_output_per_1m_tokens", usd: 64 },
      ],
      estimate_usd_per_minute: null,
      source_url: source,
      retrieved_on: "2026-11-23",
      notes: ["per_minute_estimate_unavailable", "model_marked_deprecated_by_provider"],
    },
  ],
};

describe("LiveTestConsent", () => {
  it("discloses the separately billed delegation backend for GPT-Live only", () => {
    const delegated: CatalogProvider = {
      ...gptLive,
      pricing: gptLive.pricing?.map((p) => ({ ...p, notes: ["billed_per_second", "backend_tokens_billed_separately"] })) ?? null,
    };
    const { unmount } = render(
      <LiveTestConsent provider={delegated} modelId="gpt-live-1" disabled={false} onStart={vi.fn()} />,
    );
    expect(screen.getByTestId("backend-cost-notice")).toHaveTextContent(/ek ücretlendirilir.*yalnız ses oturumunu/);
    unmount();
    render(<LiveTestConsent provider={realtime} modelId="gpt-realtime" disabled={false} onStart={vi.fn()} />);
    expect(screen.queryByTestId("backend-cost-notice")).toBeNull();
  });

  it("requires explicit acknowledgement and sends the chosen duration limit", async () => {
    const onStart = vi.fn();
    render(<LiveTestConsent provider={gptLive} modelId="gpt-live-1" disabled={false} onStart={onStart} />);
    const start = screen.getByRole("button", { name: /Canlı testi başlat/ });
    expect(start).toBeDisabled();
    expect(screen.getByTestId("live-estimate")).toHaveTextContent("~$0.0500 (60 sn)");
    await userEvent.selectOptions(screen.getByRole("combobox"), "30");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(start);
    expect(onStart).toHaveBeenCalledWith({ notice_version: "live-cost-v2", max_duration_s: 30 });
    expect(screen.getByText(/faturalandırma garantisi değildir/)).toBeInTheDocument();
    expect(screen.getByText(/2026-11-23/)).toBeInTheDocument();
  });

  it("never invents a per-minute estimate for token-billed models", () => {
    render(<LiveTestConsent provider={realtime} modelId="gpt-realtime" disabled={false} onStart={vi.fn()} />);
    expect(screen.getByTestId("live-estimate")).toHaveTextContent("Dakika başı tahmin hesaplanamıyor");
    expect(screen.getByText(/deprecated/)).toBeInTheDocument();
    expect(estimateUsd(realtime.pricing?.[0], 60)).toBeNull();
  });

  it("blocks starting when the per-run live budget is exhausted", () => {
    const exhausted = { ...gptLive, live_limits: { ...limits, remaining_live_sessions: 0 } };
    render(<LiveTestConsent provider={exhausted} modelId="gpt-live-1" disabled={false} onStart={vi.fn()} />);
    expect(screen.getByRole("checkbox")).toBeDisabled();
    expect(screen.getByRole("button", { name: /Canlı testi başlat/ })).toBeDisabled();
  });
});

describe("catalog pricing decoder", () => {
  const envelope = (pricing: unknown) =>
    JSON.stringify({
      schema_version: "1.0",
      event_id: "evt-1",
      session_id: null,
      turn_id: null,
      sequence: 0,
      timestamp_utc: "2026-11-23T10:00:00Z",
      type: "catalog.snapshot",
      payload: {
        providers: [{ ...gptLive, pricing }],
        pricing_catalog: null,
        api_key_configured: true,
      },
    });

  it("accepts official, dated prices", () => {
    expect(decodeEvent(envelope(gptLive.pricing)).type).toBe("catalog.snapshot");
  });

  it("rejects prices from an untrusted source or without a date", () => {
    const untrusted = [{ ...gptLive.pricing?.[0], source_url: "https://example.com/p" }];
    expect(() => decodeEvent(envelope(untrusted))).toThrow();
    const undated = [{ ...gptLive.pricing?.[0], retrieved_on: "yesterday" }];
    expect(() => decodeEvent(envelope(undated))).toThrow();
  });
});
