import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { readStyleNonce } from "./csp/nonce";
import { Showcase } from "./showcase/Showcase";

describe("shared UI", () => {
  it("opens the dialog with focus inside and closes it with Escape", async () => {
    const user = userEvent.setup();
    render(<Showcase platformLabel="test" />);
    const trigger = screen.getByRole("button", { name: "Diyaloğu aç" });
    await user.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "Örnek diyalog" });
    expect(dialog).toContainElement(document.querySelector<HTMLElement>(":focus"));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(trigger).toHaveFocus();
  });

  it("switches the single data-theme attribute from the keyboard without remounting", async () => {
    const user = userEvent.setup();
    render(<Showcase platformLabel="test" />);
    const list = screen.getByRole("region", { name: "Örnek liste" });
    screen.getByRole("combobox", { name: "Tema" }).focus();
    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("option", { name: "Koyu" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(document.documentElement).toHaveClass("kaiwen-scope");
    expect(screen.getByRole("region", { name: "Örnek liste" })).toBe(list);
  });

  it("shows a notification without injecting a style element and lets it be closed", async () => {
    const user = userEvent.setup();
    render(<Showcase platformLabel="test" />);
    const stylesBefore = document.querySelectorAll("style").length;
    await user.click(screen.getByRole("button", { name: "Bildirim göster" }));
    expect(screen.getAllByText("Örnek bildirim").length).toBeGreaterThan(0);
    expect(document.querySelectorAll("style")).toHaveLength(stylesBefore);
    await user.click(screen.getByRole("button", { name: "Bildirimi kapat" }));
    expect(document.querySelector("[data-slot=toast]")).toBeNull();
  });

  it("reads the style nonce when the host provides one and nothing otherwise", () => {
    expect(readStyleNonce(document)).toBeUndefined();
    const doc = document.implementation.createHTMLDocument("x");
    const style = doc.createElement("style");
    style.setAttribute("data-csp-nonce", "");
    style.nonce = "abc123";
    doc.head.append(style);
    expect(readStyleNonce(doc)).toBe("abc123");
  });

  it("keeps platform APIs out of the shared package", () => {
    const files = import.meta.glob("./**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });
    for (const [name, source] of Object.entries(files)) {
      if (name.endsWith(".test.tsx")) continue;
      expect(source, name).not.toMatch(/@tauri-apps|getUserMedia|localStorage/);
    }
    expect(readFileSync("src/styles/ui.css", "utf-8")).not.toMatch(/https?:\/\//);
  });
});
