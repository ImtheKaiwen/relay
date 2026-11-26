import "@testing-library/jest-dom/vitest";

// jsdom has no matchMedia; the theme hook and the orb call it.
window.matchMedia ??= (query: string) =>
  ({
    matches: false,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }) as unknown as MediaQueryList;

// The resizable workspace observes its size; jsdom has no layout to report.
window.ResizeObserver ??= class {
  observe() {
    return undefined;
  }
  unobserve() {
    return undefined;
  }
  disconnect() {
    return undefined;
  }
};
// A wide window by default (jsdom reports 1024): labelled sidebar with the theme buttons.
window.innerWidth = 1280;
