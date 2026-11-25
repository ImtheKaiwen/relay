import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CatalogProvider } from "../../shared/api/contracts";
import { selectionIssue } from "../../shared/state/selection";
import { ModelSelection } from "./ModelSelection";

function provider(over: Partial<CatalogProvider>): CatalogProvider {
  return {
    provider_id: "openai-realtime-gateway",
    display_name: "OpenAI Realtime (Gateway)",
    models: ["gpt-realtime"],
    capabilities: { tool_calling: true },
    verification: "not_verified",
    requires_api_key: true,
    blocked_reason: null,
    pricing: null,
    selectable: true,
    unavailable_reason: null,
    live_limits: null,
    ...over,
  };
}

const locked = provider({ selectable: false, unavailable_reason: "KEY_MISSING" });
const open = provider({});

describe("ModelSelection", () => {
  it("shows why a live model is disabled and offers to add the key", async () => {
    const onAddKey = vi.fn();
    render(
      <ModelSelection providers={[locked]} selected={null} onSelect={vi.fn()} runtimeAvailable onAddKey={onAddKey} />,
    );
    expect(screen.getByTestId("unavailable-reason").textContent).toMatch(/API anahtarı gerekli/);
    expect(screen.getByRole("button", { name: "Bu modeli kullan" })).toHaveProperty("disabled", true);
    await userEvent.click(screen.getByRole("button", { name: "API anahtarı ekle" }));
    expect(onAddKey).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["LIVE_DISABLED", /kapatılmış/],
    ["PROVIDER_UNAVAILABLE", /kullanılamıyor/],
    ["LIVE_BUDGET_EXHAUSTED", /hakkı doldu/],
  ])("explains %s", (reason, pattern) => {
    render(
      <ModelSelection
        providers={[provider({ selectable: false, unavailable_reason: reason })]}
        selected={null}
        onSelect={vi.fn()}
        runtimeAvailable
      />,
    );
    expect(screen.getByTestId("unavailable-reason").textContent).toMatch(pattern);
  });

  it("selecting only reports the choice (it never starts a session)", async () => {
    const onSelect = vi.fn();
    render(<ModelSelection providers={[open]} selected={null} onSelect={onSelect} runtimeAvailable />);
    await userEvent.click(screen.getByRole("button", { name: "Bu modeli kullan" }));
    expect(onSelect).toHaveBeenCalledWith({ providerId: "openai-realtime-gateway", modelId: "gpt-realtime" });
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("marks the current choice and flags a saved choice that is no longer valid", () => {
    render(
      <ModelSelection
        providers={[locked]}
        selected={{ providerId: "openai-realtime-gateway", modelId: "gpt-realtime" }}
        onSelect={vi.fn()}
        runtimeAvailable
        issue="KEY_MISSING"
      />,
    );
    expect(screen.getByRole("alert").textContent).toMatch(/Kayıtlı model kullanılamıyor: API anahtarı gerekli/);
    expect(screen.getByText("Seçili")).toBeTruthy();
  });

  it("lets the user refresh the list and tells them when the catalog has not arrived", async () => {
    const onRefresh = vi.fn();
    render(<ModelSelection providers={[]} selected={null} onSelect={vi.fn()} runtimeAvailable onRefresh={onRefresh} />);
    expect(screen.getByText(/Model listesi henüz alınamadı/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Listeyi yenile" }));
    expect(onRefresh).toHaveBeenCalled();
  });

  it("re-enables the button once the catalog snapshot says the key is active (key saved)", () => {
    const { rerender } = render(
      <ModelSelection providers={[locked]} selected={null} onSelect={vi.fn()} runtimeAvailable />,
    );
    expect(screen.getByRole("button", { name: "Bu modeli kullan" })).toHaveProperty("disabled", true);
    rerender(<ModelSelection providers={[open]} selected={null} onSelect={vi.fn()} runtimeAvailable />);
    expect(screen.getByRole("button", { name: "Bu modeli kullan" })).toHaveProperty("disabled", false);
    rerender(<ModelSelection providers={[locked]} selected={null} onSelect={vi.fn()} runtimeAvailable />);
    expect(screen.getByRole("button", { name: "Bu modeli kullan" })).toHaveProperty("disabled", true); // deleted
  });
});

describe("selectionIssue", () => {
  const choice = { providerId: "openai-realtime-gateway", modelId: "gpt-realtime" };
  it("is quiet until a catalog exists", () => {
    expect(selectionIssue(choice, [], false)).toBeNull();
    expect(selectionIssue(null, [open], true)).toBeNull();
  });
  it("reports gone provider, gone model and the catalog's own reason", () => {
    expect(selectionIssue(choice, [provider({ provider_id: "other" })], true)).toBe("SELECTION_PROVIDER_GONE");
    expect(selectionIssue(choice, [provider({ models: ["x"] })], true)).toBe("SELECTION_MODEL_GONE");
    expect(selectionIssue(choice, [locked], true)).toBe("KEY_MISSING");
    expect(selectionIssue(choice, [provider({ selectable: false })], true)).toBe("PROVIDER_UNAVAILABLE");
    expect(selectionIssue(choice, [open], true)).toBeNull();
  });
});
