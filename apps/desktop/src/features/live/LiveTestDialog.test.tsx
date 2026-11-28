import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CatalogProvider } from "../../shared/api/contracts";
import { LiveTestDialog } from "./LiveTestDialog";

const provider: CatalogProvider = {
  provider_id: "openai-realtime-gateway",
  display_name: "OpenAI Realtime",
  models: ["gpt-realtime"],
  capabilities: { tool_calling: true, transcripts: true },
  verification: "not_verified",
  requires_api_key: true,
  blocked_reason: null,
  pricing: null,
  selectable: true,
  unavailable_reason: null,
  live_limits: {
    notice_version: "live-cost-v1",
    default_max_duration_s: 30,
    min_max_duration_s: 15,
    max_duration_s: 120,
    warn_threshold_usd: 0.2,
    max_live_sessions_per_run: 3,
    remaining_live_sessions: 3,
  },
};

const show = (onStart = vi.fn(), onOpenChange = vi.fn()) => {
  render(
    <LiveTestDialog open provider={provider} modelId="gpt-realtime" disabled={false} onStart={onStart} onOpenChange={onOpenChange} />,
  );
  return { onStart, onOpenChange };
};

describe("paid-session consent window", () => {
  it("keeps the same rules: nothing starts without the explicit acknowledgement", async () => {
    const { onStart, onOpenChange } = show();
    expect(screen.getByRole("dialog", { name: "Canlı test (ücretli)" })).toBeInTheDocument();
    const start = screen.getByRole("button", { name: /Canlı testi başlat/ });
    expect(start).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(start);
    expect(onStart).toHaveBeenCalledWith({ notice_version: "live-cost-v1", max_duration_s: 30 });
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("can be closed without starting anything, and is not the tool approval", async () => {
    const { onStart, onOpenChange } = show();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onStart).not.toHaveBeenCalled();
  });
});
