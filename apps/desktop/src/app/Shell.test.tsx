import { act, render, screen, within } from "@testing-library/react";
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

const host = new MockHostClient();

function Harness({ state }: { state: Partial<LiveState> }) {
  const [route, setRoute] = useState<ShellRoute>("garage");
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
      setVehicleHandler: vi.fn(),
      reconnect: vi.fn(),
      refreshCatalog: vi.fn(),
    } as unknown as RuntimeController;
  });
  return (
    <Shell
      host={host}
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

const nav = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name}`) });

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

describe("Shell: the voice session outlives pages, panels and theme", () => {
  it("keeps the single microphone capture through every page, the sidebar, the panel and a theme switch", async () => {
    const user = userEvent.setup();
    const vehicle = vi.spyOn(host, "vehicleModel");
    render(<Harness state={{ sessionId: "ses-1", sessionState: "listening" }} />);
    await user.click(screen.getByRole("button", { name: "Mikrofonu aç" }));
    expect(startMicrophoneCapture).toHaveBeenCalledTimes(1);

    for (const name of ["Görevler", "Konuşmalar", "Etkinlik", "Ayarlar", "Garaj"]) {
      await user.click(nav(name));
      expect(screen.getByRole("heading", { level: 1, name })).toBeInTheDocument();
      expect(nav(name)).toHaveAttribute("aria-current", "page");
      // The dock is on every page.
      expect(screen.getByRole("button", { name: "Mikrofonu kapat" })).toHaveAttribute("aria-pressed", "true");
    }
    await user.click(nav("Ayarlar"));
    // Settings may not open a second capture.
    expect(screen.getByTestId("mic-test-blocked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Kenar çubuğunu/ }));
    await user.keyboard("{Control>}b{/Control}");
    await user.click(screen.getByRole("button", { name: "Transkript paneli" }));
    expect(screen.getByRole("complementary", { name: "Canlı transkript" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Transkript paneli" }));
    expect(screen.queryByRole("complementary", { name: "Canlı transkript" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Koyu tema" }));

    expect(stop).not.toHaveBeenCalled();
    expect(startMicrophoneCapture).toHaveBeenCalledTimes(1);
    // The garage stays mounted: the vehicle is asked for once, however many pages were visited.
    expect(vehicle).toHaveBeenCalledTimes(1);
    vehicle.mockRestore();
  }, 20_000);

  it("never offers the transcript panel beside the conversation page", async () => {
    const user = userEvent.setup();
    render(<Harness state={{ sessionId: "ses-1", sessionState: "listening" }} />);
    await user.click(screen.getByRole("button", { name: "Transkript paneli" }));
    await user.click(nav("Konuşmalar"));
    expect(screen.queryByRole("button", { name: "Transkript paneli" })).toBeNull();
    expect(screen.queryByRole("complementary", { name: "Canlı transkript" })).toBeNull();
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

  it("keeps a pending approval on screen on every page", async () => {
    const user = userEvent.setup();
    render(<Harness state={{ sessionId: "ses-1", sessionState: "listening", approvals: [approval] }} />);
    for (const name of ["Görevler", "Konuşmalar", "Etkinlik", "Ayarlar", "Garaj"]) {
      await user.click(nav(name));
      const card = screen.getByRole("alertdialog", { name: "İşlem için izniniz gerekiyor" });
      expect(card).toBeVisible();
      expect(card).toHaveTextContent("Su içmek");
      expect(card).toHaveTextContent("görev listesi");
    }
    // Two answers and nothing else: there is no way to dismiss the card into a decision.
    const answers = within(screen.getByRole("alertdialog")).getAllByRole("button");
    expect(answers.map((button) => button.textContent)).toEqual(["Reddet", "İzin ver"]);
  });
});
