import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { type LineView, Transcript } from "./dashboard/lists";

const line = (id: number): LineView => ({ id: String(id), speaker: "assistant", speakerLabel: "Relay", text: `satır ${String(id)}`, final: true });
const lines = (count: number) => Array.from({ length: count }, (_, i) => line(i));

/** jsdom has no layout: give the list a height that grows with its lines. */
function setup() {
  const view = render(<Transcript label="t" lines={lines(1)} empty="" />);
  const box = view.container.querySelector<HTMLDivElement>("[data-slot=transcript-lines]");
  if (!box) throw new Error("no list");
  let top = 0;
  const height = () => box.querySelectorAll("[data-slot=line]").length * 100;
  Object.defineProperties(box, {
    clientHeight: { get: () => 300 },
    scrollHeight: { configurable: true, get: height },
    scrollTop: {
      get: () => top,
      set: (value: number) => {
        top = Math.max(0, Math.min(value, height() - 300));
      },
    },
  });
  const show = (count: number) => {
    view.rerender(<Transcript label="t" lines={lines(count)} empty="" />);
  };
  return { box, show };
}

describe("transcript following", () => {
  it("keeps following when its own scroll event arrives after the list has grown again", () => {
    const { box, show } = setup();
    show(5);
    expect(box.scrollTop).toBe(200);
    // The event of that scroll is delivered only after two more lines were laid out.
    Object.defineProperty(box, "scrollHeight", { configurable: true, get: () => 700 });
    fireEvent.scroll(box);
    Object.defineProperty(box, "scrollHeight", { configurable: true, get: () => box.querySelectorAll("[data-slot=line]").length * 100 });
    show(8);
    expect(box.scrollTop).toBe(500);
  });

  it("stops when the reader scrolls up and resumes at the end", () => {
    const { box, show } = setup();
    show(8);
    fireEvent.scroll(box);
    box.scrollTop = 100;
    fireEvent.scroll(box);
    show(10);
    expect(box.scrollTop).toBe(100);
    box.scrollTop = 700;
    fireEvent.scroll(box);
    show(12);
    expect(box.scrollTop).toBe(900);
  });
});
