import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { initialLiveState, type LiveState } from "../features/voice/sessionReducer";
import { MockHostClient } from "../shared/api/hostClient";
import type { RuntimeClient } from "../shared/api/runtimeClient";
import { loadPreferences, type Preferences } from "../shared/state/preferences";
import { Shell, type ShellRoute } from "./Shell";
import type { RuntimeController } from "./useRuntime";

const stop = vi.fn().mockResolvedValue(undefined);
const startMicrophoneCapture = vi.fn();

vi.mock("../shared/audio/capture", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../shared/audio/capture")>()),
  startMicrophoneCapture: (...args: unknown[]) => startMicrophoneCapture(...args) as unknown,
}));

beforeEach(() => {
  stop.mockClear();
  startMicrophoneCapture.mockReset();
  startMicrophoneCapture.mockResolvedValue({
    stop,
    stats: () => ({ signalSeen: true, silentMs: 0, dropped: 0 }),
  });
  window.localStorage.clear();
});

function Harness({ state }: { state: Partial<LiveState> }) {
  const [route, setRoute] = useState<ShellRoute>("live");
  const [prefs, setPrefs] = useState<Preferences>({
    ...loadPreferences(),
    model: { providerId: "fake-scripted", modelId: "fake-scripted-v1" },
  });
  const [runtime] = useState(() => {
    const client = { request: vi.fn().mockResolvedValue({ ok: true }), sendAudio: vi.fn() };
    return {
      state: { ...initialLiveState, connection: "open", ...state },
      dispatch: vi.fn(),
      runtimeStatus: null,
      getClient: () => client as unknown as RuntimeClient,
      setAudioHandler: vi.fn(),
      reconnect: vi.fn(),
      refreshCatalog: vi.fn(),
    } as unknown as RuntimeController;
  });
  return (
    <Shell
      host={new MockHostClient()}
      runtime={runtime}
      prefs={prefs}
      updatePrefs={(patch) => {
        setPrefs((current) => ({ ...current, ...patch }));
      }}
      route={route}
      setRoute={setRoute}
    />
  );
}

describe("Shell: the voice session outlives screen and theme changes", () => {
  it("keeps the single microphone capture open through Settings and a theme switch", async () => {
    const user = userEvent.setup();
    render(<Harness state={{ sessionId: "ses-1", sessionState: "listening" }} />);
    await user.click(screen.getByRole("button", { name: "Mikrofonu aç" }));
    expect(startMicrophoneCapture).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Koyu tema" }));
    await user.click(screen.getByRole("button", { name: "Ayarlar" }));
    // The header says audio is live, and Settings may not open a second capture.
    expect(screen.getByRole("button", { name: "Mikrofon açık" })).toBeInTheDocument();
    expect(screen.getByTestId("mic-test-blocked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Açık tema" }));
    await user.click(screen.getByRole("button", { name: "Mikrofon açık" }));

    expect(screen.getByRole("button", { name: "Mikrofonu kapat" })).toHaveAttribute("aria-pressed", "true");
    expect(stop).not.toHaveBeenCalled();
    expect(startMicrophoneCapture).toHaveBeenCalledTimes(1);
  });

  it("still releases the microphone when the app frame goes away", async () => {
    const user = userEvent.setup();
    const view = render(<Harness state={{ sessionId: "ses-1", sessionState: "listening" }} />);
    await user.click(screen.getByRole("button", { name: "Mikrofonu aç" }));
    await act(async () => {
      view.unmount();
      await Promise.resolve();
    });
    expect(stop).toHaveBeenCalledTimes(1);
  });

  it("keeps a pending approval visible whichever panel tab is open", async () => {
    const user = userEvent.setup();
    const approval = {
      approval_id: "apr-1",
      call_id: "call-1",
      action: "tasks.add",
      target: { title: "Su içmek" },
      params_hash: "a".repeat(64),
      expires_at: new Date(Date.now() + 60_000).toISOString(),
      prompt_key: "approval.tasks_add",
      scope: "once" as const,
    };
    render(<Harness state={{ sessionId: "ses-1", sessionState: "listening", approvals: [approval] }} />);
    await user.click(screen.getByRole("tab", { name: /Transkript/ }));
    expect(screen.getByRole("alertdialog")).toBeVisible();
    expect(screen.getByText("Su içmek")).toBeInTheDocument();
  });
});
