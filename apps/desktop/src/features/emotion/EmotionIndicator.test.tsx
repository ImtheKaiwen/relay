import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { EmotionObservation, EmotionStatus } from "../../shared/api/contracts";
import { EmotionIndicator } from "./EmotionIndicator";

const ready: EmotionStatus = {
  mode: "visual_only",
  model_state: "ready",
  reason: null,
  source: "local_emotion_model",
  model_id: "ser-v5-runtime-int8",
  model_version: "2026-11-15",
  adaptive_available: false,
  adaptive_blocked_reason: "PROVIDER_CONTEXT_UNSUPPORTED",
  queue_capacity: 2,
};

function obs(over: Partial<EmotionObservation>): EmotionObservation {
  return {
    source: "local_emotion_model",
    model_id: "ser-v5-runtime-int8",
    model_version: "2026-11-15",
    label: "happy",
    uncertain: false,
    confidence: null,
    confidence_kind: "uncalibrated_model_score",
    quality: "usable",
    latency_ms: 250,
    capture_window: { start_monotonic_ms: 0, end_monotonic_ms: 3000 },
    ...over,
  };
}

describe("EmotionIndicator (real model states)", () => {
  it("shows a Turkish label as an estimate and never a percentage", () => {
    render(<EmotionIndicator status={ready} observation={obs({})} />);
    expect(screen.getByText("Tahmini ses tonu: Neşeli")).toBeTruthy();
    expect(screen.getByText(/kesin duygu tespiti değildir/)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/%/);
  });

  it("maps no-speech and non-speech windows instead of forcing a class", () => {
    const { rerender } = render(
      <EmotionIndicator status={ready} observation={obs({ label: null, uncertain: true, quality: "silence" })} />,
    );
    expect(screen.getByText("Konuşma algılanmadı")).toBeTruthy();
    rerender(
      <EmotionIndicator
        status={ready}
        observation={obs({ label: null, uncertain: true, quality: "out_of_domain" })}
      />,
    );
    expect(screen.getByText(/Konuşma dışı ses/)).toBeTruthy();
  });

  it("explains why the model is unavailable", () => {
    render(
      <EmotionIndicator
        status={{ ...ready, model_state: "unavailable", reason: "MODEL_INTEGRITY_FAILED" }}
        observation={null}
      />,
    );
    expect(screen.getByText(/doğrulanamadı/)).toBeTruthy();
  });

  it("labels the test adapter as not a model and falls back for unknown labels", () => {
    render(
      <EmotionIndicator
        status={{ ...ready, source: "test_fake_adapter" }}
        observation={obs({ label: "test_class_a", source: "test_fake_adapter" })}
      />,
    );
    expect(screen.getByText(/TEST ADAPTÖRÜ/)).toBeTruthy();
    expect(screen.getByText("Tahmini ses tonu: test_class_a")).toBeTruthy();
  });

  it("tells the user where to fix a missing model folder and offers to open Settings", async () => {
    const open = vi.fn();
    render(
      <EmotionIndicator
        status={{ ...ready, model_state: "unavailable", reason: "MODEL_NOT_PROVIDED" }}
        observation={null}
        onOpenSettings={open}
      />,
    );
    expect(screen.getByText(/model klasörü seçilmedi \(Ayarlar > Yerel duygu modeli\)/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Yerel duygu modeli ayarlarını aç" }));
    expect(open).toHaveBeenCalledTimes(1);
  });

  it("shows no settings shortcut while the model works or analysis is off", () => {
    const { rerender } = render(<EmotionIndicator status={ready} observation={null} onOpenSettings={vi.fn()} />);
    expect(screen.queryByRole("button")).toBeNull();
    rerender(
      <EmotionIndicator
        status={{ ...ready, mode: "off", model_state: "off" }}
        observation={null}
        onOpenSettings={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button")).toBeNull();
  });
});
