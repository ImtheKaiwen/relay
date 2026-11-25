import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LevelMeter } from "./LevelMeter";

describe("LevelMeter", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("follows the level ref while active and shows nothing while inactive", () => {
    const level = { current: 0 };
    const { rerender } = render(<LevelMeter level={level} active label="Giriş seviyesi" />);
    const meter = screen.getByRole("meter", { name: "Giriş seviyesi" });
    expect(meter.getAttribute("aria-valuenow")).toBe("0");
    level.current = 0.6;
    act(() => {
      vi.advanceTimersByTime(250);
    });
    expect(meter.getAttribute("aria-valuenow")).toBe("60");
    expect(screen.getByTestId("level-fill").style.width).toBe("60%");
    level.current = 0.2;
    act(() => {
      vi.advanceTimersByTime(250);
    });
    expect(meter.getAttribute("aria-valuenow")).toBe("20");
    rerender(<LevelMeter level={level} active={false} label="Giriş seviyesi" />);
    expect(meter.getAttribute("aria-valuenow")).toBe("0");
  });
});
