import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MockHostClient } from "../shared/api/hostClient";
import { App } from "./App";

beforeEach(() => {
  window.localStorage.clear();
  vi.useRealTimers();
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockReturnValue({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }),
  });
});

async function passSplash() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 750));
  });
}

describe("App flow (mock host)", () => {
  it("shows a text-only splash, then onboarding with emotion OFF by default", async () => {
    render(<App host={new MockHostClient()} />);
    expect(screen.getByText("Relay")).toBeInTheDocument();
    await passSplash();
    expect(screen.getByRole("heading", { name: "Karşınızda Relay." })).toBeInTheDocument();
    for (let i = 0; i < 3; i += 1) await userEvent.click(screen.getByRole("button", { name: "İleri" }));
    const switches = screen.getAllByRole("switch");
    expect(switches[0]).not.toBeChecked();
    expect(switches[1]).not.toBeChecked();
    expect(switches[1]).toBeDisabled();
  });

  it("labels the mock host clearly and never persists the API key", async () => {
    render(<App host={new MockHostClient()} />);
    await passSplash();
    await userEvent.click(screen.getByRole("button", { name: "Atla" }));
    expect(screen.getByRole("note")).toHaveTextContent("Önizleme modu");
    const input = screen.getByPlaceholderText("sk-…");
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    const canary = "sk-canary0123456789abcdefghijkl";
    await userEvent.type(input, canary);
    await userEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    expect(screen.queryByDisplayValue(canary)).toBeNull();
    const storage = Object.keys(window.localStorage)
      .map((key) => window.localStorage.getItem(key))
      .join("|");
    expect(storage).not.toContain(canary);
    expect(document.body.innerHTML).not.toContain(canary);
  });

  it("rejects a malformed key with a safe message", async () => {
    render(<App host={new MockHostClient()} />);
    await passSplash();
    await userEvent.click(screen.getByRole("button", { name: "Atla" }));
    await userEvent.type(screen.getByPlaceholderText("sk-…"), "not-a-key");
    await userEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    expect(screen.getByText("Anahtar biçimi geçersiz görünüyor.")).toBeInTheDocument();
  });
});
