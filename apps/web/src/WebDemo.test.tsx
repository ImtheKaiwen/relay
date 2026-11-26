import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { WebDemo } from "./WebDemo";

describe("web demo shell", () => {
  it("uses the shared UI and says plainly that it is a demo", () => {
    render(<WebDemo />);
    expect(screen.getByRole("note")).toHaveTextContent("DEMO: gerçek asistan değil");
    expect(screen.getByRole("group", { name: "Tema" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Sesli asistan" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Sahne" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Ana gezinme" })).toBeInTheDocument();
  });

  it("navigates the same pages as the desktop app and keeps the dock on each", async () => {
    const user = userEvent.setup();
    render(<WebDemo />);
    for (const name of ["Görevler", "Konuşmalar", "Etkinlik", "Ayarlar", "Garaj"]) {
      await user.click(screen.getByRole("button", { name: new RegExp(`^${name}`) }));
      expect(screen.getByRole("heading", { level: 1, name })).toBeInTheDocument();
      expect(screen.getByRole("region", { name: "Sesli asistan" })).toBeInTheDocument();
    }
  });

  it("shows the approval card in the demo and adds only a sample row when approved", async () => {
    const user = userEvent.setup();
    render(<WebDemo />);
    await user.click(screen.getByRole("button", { name: "İzin bekliyor" }));
    expect(screen.getByRole("alertdialog", { name: "İşlem için izniniz gerekiyor" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "İzin ver" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await user.click(screen.getByRole("button", { name: /^Görevler/ }));
    expect(screen.getAllByText("Su içmek (örnek)").length).toBeGreaterThan(0);
  });

  it("asks for no key and depends on no desktop API", () => {
    const { container } = render(<WebDemo />);
    expect(container.querySelector("input")).toBeNull();
    const files = import.meta.glob("./**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });
    for (const [name, source] of Object.entries(files)) {
      if (name.includes(".test.")) continue;
      expect(source, name).not.toMatch(/@tauri-apps|WebSocket|getUserMedia|fetch\(/);
    }
  });
});
