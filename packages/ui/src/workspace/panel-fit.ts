/*
 * When may the transcript sit BESIDE the workspace? Only if the workspace keeps a usable width for
 * the stage (the 3D vehicle of WP-05D). Decided from the measured space - window size minus the
 * sidebar - not from a window breakpoint.
 */

export const PANEL_WIDTH = { min: 280, default: 352, max: 560 } as const;

/** The narrowest workspace a docked panel may leave behind. */
export const WORKSPACE_MIN = 640;

/** The handle between the two. */
const HANDLE = 1;

/**
 * Widest the docked panel may be, or `null` when it must not dock at all (use the sheet).
 * `available` is the width right of the sidebar; 0 or null means "not measured" (no layout).
 */
export function panelRoom(available: number | null): number | null {
  if (!available) return PANEL_WIDTH.max;
  const room = Math.min(PANEL_WIDTH.max, Math.floor(available - WORKSPACE_MIN - HANDLE));
  return room >= PANEL_WIDTH.min ? room : null;
}
