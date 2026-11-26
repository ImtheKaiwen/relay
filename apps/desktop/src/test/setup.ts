import "@testing-library/jest-dom/vitest";

// jsdom has no matchMedia; the theme hook and the orb call it.
window.matchMedia ??= (query: string) =>
  ({
    matches: false,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }) as unknown as MediaQueryList;
