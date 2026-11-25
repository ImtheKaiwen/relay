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

const EMPTY: EmotionConfigView = { model_dir: null, python: null, source: "none", effective_model_dir: null };
const MODEL = "C:\\models\\ser_v5_runtime";
const PY = "C:\\venv\\Scripts\\python.exe";

function status(over: Partial<EmotionStatus>): EmotionStatus {
  return {
    mode: "visual_only",
    model_state: "unavailable",
    reason: "MODEL_NOT_PACKAGED",
    source: "local_emotion_model",
    model_id: null,
    model_version: null,
    adaptive_available: false,
    adaptive_blocked_reason: "PROVIDER_CONTEXT_UNSUPPORTED",
    queue_capacity: 2,
    ...over,
  };
}

function host(over: Partial<DesktopHostClient> = {}): DesktopHostClient {
  return Object.assign(new MockHostClient(), {
    emotionConfig: () => Promise.resolve(EMPTY),
    pickEmotionModelDir: () => Promise.resolve(MODEL),
    pickEmotionPython: () => Promise.resolve(PY),
    ...over,
  });
}

describe("EmotionModelConfig", () => {
  it("explains the situation with no model folder and keeps voice unaffected", async () => {
    render(<EmotionModelConfig host={host()} status={status({})} onApplied={vi.fn()} />);
    expect(await screen.findByText(/sesli görüşme etkilenmez/)).toBeTruthy();
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/bu paket duygu modeli/);
    expect(screen.getByRole("button", { name: "Kaydet ve uygula" })).toHaveProperty("disabled", true);
  });

  it("picks both paths with the native dialogs, saves and applies them", async () => {
    const saved: EmotionConfigView = { model_dir: MODEL, python: PY, source: "saved", effective_model_dir: MODEL };
    const save = vi.fn().mockResolvedValue(saved);
    const onApplied = vi.fn();
    render(<EmotionModelConfig host={host({ saveEmotionConfig: save })} status={status({})} onApplied={onApplied} />);
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    await userEvent.click(screen.getByRole("button", { name: "python.exe seç…" }));
    expect(screen.getByTestId("emotion-model-dir").textContent).toBe(MODEL);
    expect(screen.getByTestId("emotion-python").textContent).toBe(PY);
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    await waitFor(() => {
      expect(onApplied).toHaveBeenCalledTimes(1);
    });
    expect(save).toHaveBeenCalledWith(MODEL, PY);
    expect(screen.getByRole("status").textContent).toMatch(/Kaydedildi/);
    expect(screen.getByText(/Ayarlar'da seçtiğiniz klasör/)).toBeTruthy();
  });

  it("shows the host's validation error for a wrong folder and a non-Python file", async () => {
    const save = vi.fn().mockRejectedValue(new HostError("EMOTION_MODEL_FILES_MISSING"));
    render(<EmotionModelConfig host={host({ saveEmotionConfig: save })} status={null} onApplied={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/SER v5 modeline benzemiyor/);
    save.mockRejectedValue(new HostError("EMOTION_PYTHON_INVALID"));
    await userEvent.click(screen.getByRole("button", { name: "Kaydet ve uygula" }));
    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toMatch(/python\.exe\) değil/);
    });
  });

  it("a cancelled dialog changes nothing and a picker failure is reported, not thrown", async () => {
    const cancelled = host({ pickEmotionModelDir: () => Promise.resolve(null) });
    const { unmount } = render(<EmotionModelConfig host={cancelled} status={null} onApplied={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    expect(screen.getByTestId("emotion-model-dir").textContent).toBe("Seçilmedi");
    unmount();
    const failing = host({ pickEmotionModelDir: () => Promise.reject(new HostError("EMOTION_PICKER_FAILED")) });
    render(<EmotionModelConfig host={failing} status={null} onApplied={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Klasör seç…" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/seçici açılamadı/);
  });

  it("shows the saved choice after a restart, offers to clear it, and reports the load reason", async () => {
    const saved: EmotionConfigView = { model_dir: MODEL, python: PY, source: "saved", effective_model_dir: MODEL };
    const clear = vi.fn().mockResolvedValue(EMPTY);
    render(
      <EmotionModelConfig
        host={host({ emotionConfig: () => Promise.resolve(saved), saveEmotionConfig: clear })}
        status={status({ reason: "MODEL_INTEGRITY_FAILED" })}
        onApplied={vi.fn()}
      />,
    );
    await waitFor(() => {
      expect(screen.getByTestId("emotion-model-dir").textContent).toBe(MODEL);
    });
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/doğrulanamadı/);
    await userEvent.click(screen.getByRole("button", { name: "Seçimi temizle" }));
    expect(clear).toHaveBeenCalledWith(null, null);
  });

  it("explains a Python without the runtime packages", () => {
    render(
      <EmotionModelConfig host={host()} status={status({ reason: "RUNTIME_DEPS_MISSING" })} onApplied={vi.fn()} />,
    );
    expect(screen.getByTestId("emotion-model-status").textContent).toMatch(/numpy, onnxruntime veya relay-runtime/);
  });
});
