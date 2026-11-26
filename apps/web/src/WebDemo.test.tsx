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
    expect(screen.getByRole("tab", { name: /Görevler/ })).toBeInTheDocument();
  });

  it("shows the approval card in the demo and adds only a sample row when approved", async () => {
    const user = userEvent.setup();
    render(<WebDemo />);
    await user.click(screen.getByRole("button", { name: "İzin bekliyor" }));
    expect(screen.getByRole("alertdialog", { name: "Örnek onay" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yalnız bu kez izin ver" }));
    expect(screen.getByText("Su içmek (örnek)")).toBeInTheDocument();
    expect(screen.queryByRole("alertdialog")).toBeNull();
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
