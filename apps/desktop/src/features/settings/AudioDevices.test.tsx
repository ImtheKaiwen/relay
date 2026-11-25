import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { saveAudioPrefs } from "../../shared/state/preferences";
import { AudioDevices } from "./AudioDevices";

const devices = [
  { kind: "audioinput", deviceId: "m1", label: "USB Mikrofon" },
  { kind: "audioinput", deviceId: "m2", label: "Dizüstü Mikrofon" },
  { kind: "audiooutput", deviceId: "s1", label: "Kulaklık" },
] as MediaDeviceInfo[];

function stubMedia(permission: PermissionState) {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      enumerateDevices: () => Promise.resolve(devices),
      getUserMedia: vi.fn().mockRejectedValue(new DOMException("no", "NotAllowedError")),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    },
  });
  Object.defineProperty(navigator, "permissions", {
    configurable: true,
    value: { query: () => Promise.resolve({ state: permission }) },
  });
}

beforeEach(() => {
  window.localStorage.clear();
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("AudioDevices microphone test phases", () => {
  it("shows an explicit 'waiting for permission' phase and a clear message when nobody answers", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      stubMedia("prompt");
      (navigator.mediaDevices.getUserMedia as ReturnType<typeof vi.fn>).mockReturnValue(new Promise(() => undefined));
      render(<AudioDevices />);
      await screen.findByRole("option", { name: "USB Mikrofon" });
      await userEvent.click(screen.getByRole("button", { name: /Mikrofonu test et/ }));
      expect(screen.getByTestId("test-phase").textContent).toMatch(/İzin bekleniyor/);
      await vi.advanceTimersByTimeAsync(21_000);
      expect((await screen.findByRole("alert")).textContent).toMatch(/izni yanıtlanmadı/);
      expect(screen.getByTestId("test-phase").textContent).toBe(""); // not stuck in a busy state
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps a visible level meter and a result area for the test", () => {
    stubMedia("granted");
    render(<AudioDevices />);
    expect(screen.getByTestId("level-meter")).toBeTruthy();
    expect(screen.queryByTestId("test-result")).toBeNull();
  });
});

describe("AudioDevices (functional settings)", () => {
  it("lists the microphones and speakers and persists the choice", async () => {
    stubMedia("granted");
    render(<AudioDevices />);
    await screen.findByRole("option", { name: "USB Mikrofon" });
    expect(screen.getByRole("option", { name: "Kulaklık" })).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Mikrofon"), "m2");
    expect(window.localStorage.getItem("relay.audio.v1")).toContain("m2");
    expect(screen.getByText(/Mikrofon izni: verildi/)).toBeTruthy();
  });

  it("explains a denied permission and a failing test without crashing", async () => {
    stubMedia("denied");
    render(<AudioDevices />);
    await screen.findByText(/Mikrofon izni: reddedildi/);
    expect(screen.getByRole("alert")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: /Mikrofonu test et/ }));
    await waitFor(() => {
      expect(screen.getAllByText(/Mikrofon izni reddedildi/).length).toBeGreaterThan(0);
    });
  });

  it("warns when the saved microphone is gone and falls back to the system default", async () => {
    saveAudioPrefs({ micDeviceId: "unplugged", speakerDeviceId: null, rawAudio: false });
    stubMedia("granted");
    render(<AudioDevices />);
    await screen.findByText(/Seçili mikrofon bulunamadı/);
    expect(screen.getByLabelText<HTMLSelectElement>("Mikrofon").value).toBe("");
  });

  it("states honestly that output selection is unsupported when setSinkId is missing", async () => {
    stubMedia("granted");
    render(<AudioDevices />);
    await screen.findByText(/çıkış cihazı seçmeyi desteklemiyor/);
    expect(screen.getByLabelText<HTMLSelectElement>("Hoparlör").disabled).toBe(true);
  });
});
