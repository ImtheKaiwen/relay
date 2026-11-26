import { render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { ink } from "./voice/ink";
import { Orb } from "./voice/orb";
import { Waveform } from "./voice/waveform";
import { useWorkspaceActive, WorkspacePages } from "./workspace/page";
import { PAGE_IDS, type PageId } from "./workspace/pages";
import { PANEL_WIDTH, panelRoom, WORKSPACE_MIN } from "./workspace/panel-fit";

const SEMANTIC = /^--(destructive|destructive-foreground|warning)$/;

function hexIsNeutral(hex: string): boolean {
  const h = hex.length === 4 ? hex.slice(1).replace(/./g, "$&$&") : hex.slice(1, 7);
  return h.slice(0, 2) === h.slice(2, 4) && h.slice(2, 4) === h.slice(4, 6);
}

describe("premium monochrome", () => {
  it("defines only grays, apart from the semantic error and warning tokens", () => {
    const css = readFileSync("src/styles/tokens.css", "utf-8");
    const declarations = [...css.matchAll(/(--[a-z-]+):\s*(#[0-9a-f]{3,8})/gi)];
    expect(declarations.length).toBeGreaterThan(40);
    for (const [, name, hex] of declarations) {
      if (!SEMANTIC.test(name ?? "")) expect(hexIsNeutral(hex ?? ""), `${name ?? ""}: ${hex ?? ""}`).toBe(true);
    }
    expect(css).not.toMatch(/gradient|hsl\(|oklch\(/);
  });

  it("keeps canvas colours gray when the minifier shortens a token", () => {
    expect(ink("#fff", 1)).toBe("rgb(255 255 255 / 1)");
    expect(ink(" #ffffff ", 0.5)).toBe("rgb(255 255 255 / 0.5)");
    expect(ink("#444", 1)).toBe("rgb(68 68 68 / 1)");
    const css = readFileSync("src/styles/tokens.css", "utf-8");
    for (const [, hex] of css.matchAll(/--orb-[a-z]+:\s*(#[0-9a-f]{6})/gi)) {
      const channels = /rgb\((\d+) (\d+) (\d+)/.exec(ink(hex ?? "", 1))?.slice(1);
      expect(new Set(channels).size).toBe(1);
    }
  });

  it("overrides every coloured token of the legacy package", () => {
    const css = readFileSync("src/styles/tokens.css", "utf-8");
    for (const name of ["status-info", "status-success", "chart-series-primary", "focus-ring", "action-primary-bg"]) {
      expect(css).toContain(`--kw-${name}:`);
    }
  });

  it("draws the voice visuals without a canvas context and without asking for audio", () => {
    const level = { current: 0.5 };
    const { container } = render(
      <>
        <Orb state="speaking" level={level} />
        <Waveform level={level} active />
      </>,
    );
    const canvases = container.querySelectorAll("canvas");
    expect(canvases).toHaveLength(2);
    for (const canvas of canvases) expect(canvas).toHaveAttribute("aria-hidden", "true");
  });

  it("docks the transcript only while the workspace stays usable", () => {
    // 960 px window with the icon sidebar: too little for both, so the sheet is used.
    expect(panelRoom(960 - 64)).toBeNull();
    const first = WORKSPACE_MIN + PANEL_WIDTH.min + 1;
    expect(panelRoom(first - 1)).toBeNull();
    expect(panelRoom(first)).toBe(PANEL_WIDTH.min);
    for (let width = first; width <= 2600; width += 37) {
      expect(width - (panelRoom(width) ?? 0)).toBeGreaterThan(WORKSPACE_MIN);
      expect(panelRoom(width)).toBeLessThanOrEqual(PANEL_WIDTH.max);
    }
    expect(panelRoom(null)).toBe(PANEL_WIDTH.max);
  });

  it("mounts only the active page, except the garage which stays hidden and inactive", () => {
    function Probe({ name }: { name: string }) {
      return <p>{`${name}:${useWorkspaceActive() ? "on" : "off"}`}</p>;
    }
    const render_ = Object.fromEntries(PAGE_IDS.map((id) => [id, () => <Probe name={id} />])) as Record<PageId, () => ReactNode>;
    const view = render(<WorkspacePages page="garage" render={render_} />);
    expect(screen.getByText("garage:on")).toBeVisible();
    view.rerender(<WorkspacePages page="tasks" render={render_} />);
    expect(screen.getByText("garage:off")).not.toBeVisible();
    expect(screen.getByText("tasks:on")).toBeVisible();
    view.rerender(<WorkspacePages page="settings" render={render_} />);
    expect(screen.queryByText(/^tasks:/)).toBeNull();
    expect(screen.getByText("garage:off")).toBeInTheDocument();
    // A sub-screen (model choice) over the garage also deactivates it without unmounting.
    view.rerender(<WorkspacePages page="garage" render={render_} />);
    const node = screen.getByText("garage:on");
    view.rerender(<WorkspacePages page="garage" render={render_} override={<p>alt ekran</p>} />);
    expect(screen.getByText("garage:off")).toBe(node);
  });
});
