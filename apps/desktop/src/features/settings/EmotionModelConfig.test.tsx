import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { EmotionStatus } from "../../shared/api/contracts";
import {
  type DesktopHostClient,
  type EmotionConfigView,
  HostError,
  MockHostClient,
} from "../../shared/api/hostClient";
import { EmotionModelConfig } from "./EmotionModelConfig";

const EMPTY: EmotionConfigView = {
  model_dir: null,
  python: null,
  source: "none",
  effective_model_dir: null,
  bundled: false,
  developer_mode: false,
};
const END_USER: EmotionConfigView = { ...EMPTY, source: "resource", bundled: true };
const DEV: EmotionConfigView = { ...EMPTY, developer_mode: true };
const MODEL = "C:\\models\\ser_v5_runtime";
const PY = "C:\\venv\\Scripts\\python.exe";

function status(over: Partial<EmotionStatus>): EmotionStatus {
  return {
    mode: "visual_only",
    model_state: "unavailable",
    reason: "MODEL_NOT_PROVIDED",
    source: "local_emotion_model",
    model_id: null,
    model_version: null,
    adaptive_available: false,
    adaptive_blocked_reason: "PROVIDER_CONTEXT_UNSUPPORTED",
    queue_capacity: 2,
    ...over,
  };
}

function host(view: EmotionConfigView, over: Partial<DesktopHostClient> = {}): DesktopHostClient {
  return Object.assign(new MockHostClient(), {
    emotionConfig: () => Promise.resolve(view),
    pickEmotionModelDir: () => Promise.resolve(MODEL),
    pickEmotionPython: () => Promise.resolve(PY),
    ...over,
  });
}

const noop = () => Promise.resolve();

describe("EmotionModelConfig - end user (zero configuration)", () => {
  it("shows only status and the bundled model: no folder, Python or path controls", async () => {
    render(
      <EmotionModelConfig
        host={host(END_USER)}
        status={status({ model_state: "ready", reason: null })}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    expect((await screen.findByTestId("emotion-model-presence")).textContent).toMatch(/kuruluma dahil/);
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/Hazır/);
    expect(screen.queryByTestId("emotion-dev-block")).toBeNull();
    expect(screen.queryByRole("button", { name: /Klasör seç|python\.exe seç|Kaydet ve uygula/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Onar/ })).toBeNull(); // nothing to repair
  });

  it("maps loading and off to plain words", () => {
    const { rerender } = render(
      <EmotionModelConfig
        host={host(END_USER)}
        status={status({ model_state: "loading", reason: null })}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/Yükleniyor/);
    rerender(
      <EmotionModelConfig
        host={host(END_USER)}
        status={status({ mode: "off", model_state: "off", reason: null })}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/Kapalı/);
  });

  it("offers 'Onar / Yeniden dene' when the model fails and runs the repair", async () => {
    const onRepair = vi.fn().mockResolvedValue(undefined);
    render(
      <EmotionModelConfig
        host={host(END_USER)}
        status={status({ reason: "MODEL_INTEGRITY_FAILED" })}
        onApplied={vi.fn()}
        onRepair={onRepair}
      />,
    );
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/Kullanılamıyor.*doğrulanamadı/);
    await userEvent.click(screen.getByRole("button", { name: "Onar / Yeniden dene" }));
    expect(onRepair).toHaveBeenCalledTimes(1);
  });

  it("says plainly when this installer has no model and that voice is unaffected", async () => {
    render(
      <EmotionModelConfig
        host={host(EMPTY)}
        status={status({ reason: "MODEL_NOT_PROVIDED" })}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    expect((await screen.findByTestId("emotion-model-presence")).textContent).toMatch(
      /bu kurulumda yok.*sesli görüşme etkilenmez/,
    );
  });
});

describe("EmotionModelConfig - developer-only external model", () => {
  it("picks both paths with the native dialogs, saves and applies them", async () => {
    const saved: EmotionConfigView = { ...DEV, model_dir: MODEL, python: PY, source: "saved", effective_model_dir: MODEL };
    const save = vi.fn().mockResolvedValue(saved);
    const onApplied = vi.fn();
    render(
      <EmotionModelConfig
        host={host(DEV, { saveEmotionConfig: save })}
        status={status({})}
        onApplied={onApplied}
        onRepair={noop}
      />,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    await userEvent.click(screen.getByRole("button", { name: "python.exe seç…" }));
    expect(screen.getByTestId("emotion-model-dir").textContent).toBe(MODEL);
    expect(screen.getByTestId("emotion-python").textContent).toBe(PY);
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    await waitFor(() => {
      expect(onApplied).toHaveBeenCalledTimes(1);
    });
    expect(save).toHaveBeenCalledWith(MODEL, PY);
  });

  it("shows the host's validation error and a refused developer-only call", async () => {
    const save = vi.fn().mockRejectedValue(new HostError("EMOTION_MODEL_FILES_MISSING"));
    render(
      <EmotionModelConfig
        host={host(DEV, { saveEmotionConfig: save })}
        status={null}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/SER v5 modeline benzemiyor/);
    save.mockRejectedValue(new HostError("EMOTION_DEV_ONLY"));
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toMatch(/yalnız geliştirici modunda/);
    });
  });

  it("a cancelled dialog changes nothing and a picker failure is reported, not thrown", async () => {
    const cancelled = host(DEV, { pickEmotionModelDir: () => Promise.resolve(null) });
    const { unmount } = render(
      <EmotionModelConfig host={cancelled} status={null} onApplied={vi.fn()} onRepair={noop} />,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    expect(screen.getByTestId("emotion-model-dir").textContent).toBe("Seçilmedi");
    unmount();
    const failing = host(DEV, { pickEmotionModelDir: () => Promise.reject(new HostError("EMOTION_PICKER_FAILED")) });
    render(<EmotionModelConfig host={failing} status={null} onApplied={vi.fn()} onRepair={noop} />);
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/seçici açılamadı/);
  });

  it("can clear a saved developer choice", async () => {
    const saved: EmotionConfigView = { ...DEV, model_dir: MODEL, python: PY, source: "saved", effective_model_dir: MODEL };
    const clear = vi.fn().mockResolvedValue(DEV);
    render(
      <EmotionModelConfig
        host={host(saved, { saveEmotionConfig: clear })}
        status={status({ reason: "MODEL_INTEGRITY_FAILED" })}
        onApplied={vi.fn()}
        onRepair={noop}
      />,
    );
    await waitFor(() => {
      expect(screen.getByTestId("emotion-model-dir").textContent).toBe(MODEL);
    });
    await userEvent.click(screen.getByRole("button", { name: "Seçimi temizle" }));
    expect(clear).toHaveBeenCalledWith(null, null);
  });
});
