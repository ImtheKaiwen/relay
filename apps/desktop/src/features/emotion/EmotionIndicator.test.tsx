import { act, render, screen } from "@testing-library/react";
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
  adaptive_available: true,
  adaptive_blocked_reason: null,
  queue_capacity: 2,
};

function obs(over: Partial<EmotionObservation>): EmotionObservation {
  const label = over.label === undefined ? "happy" : over.label;
  const validity =
    over.quality === "silence"
      ? "no_speech"
      : over.quality === "out_of_domain"
        ? "not_speech"
        : label === null
          ? "low_confidence"
          : "valid";
  return {
    session_id: "ses-1",
    emotion: validity === "valid" ? (label ?? "neutral") : "neutral",
    validity,
    valid_for_ms: 8000,
    timestamp_ms: 1,
    energy: 0.5,
    model_status: "ready",
    model_score: 0.9,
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

  it("says low confidence is treated as neutral", () => {
    render(<EmotionIndicator status={ready} observation={obs({ label: null, uncertain: true })} />);
    expect(screen.getByText("Düşük güven — nötr kabul edildi")).toBeTruthy();
  });

  it("distinguishes ready from analysing", () => {
    const { rerender } = render(<EmotionIndicator status={ready} observation={null} />);
    expect(screen.getByText(/^Hazır/)).toBeTruthy();
    rerender(<EmotionIndicator status={ready} observation={null} listening />);
    expect(screen.getByText("Analiz ediliyor…")).toBeTruthy();
  });

  it("stops showing an estimate once it is too old", () => {
    vi.useFakeTimers();
    render(<EmotionIndicator status={ready} observation={obs({})} listening />);
    expect(screen.getByText(/Neşeli/)).toBeTruthy();
    act(() => {
      vi.advanceTimersByTime(8001);
    });
    expect(screen.queryByText(/Neşeli/)).toBeNull();
    vi.useRealTimers();
  });

  it("offers to load a failed model again", async () => {
    const retry = vi.fn();
    render(
      <EmotionIndicator
        status={{ ...ready, model_state: "unavailable", reason: "MODEL_LOAD_FAILED" }}
        observation={null}
        onRetry={retry}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Yeniden dene" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("shows the style note only in adaptive mode", () => {
    const guidance = { state: "applied", tone: "calm" } as const;
    const { rerender } = render(<EmotionIndicator status={ready} observation={null} guidance={guidance} />);
    expect(screen.queryByText(/tarz notu \(deneysel\)/)).toBeNull();
    rerender(
      <EmotionIndicator status={{ ...ready, mode: "adaptive" }} observation={null} guidance={guidance} />,
    );
    expect(screen.getByText("Konuşma tarzı notu (deneysel): sakin ve net")).toBeTruthy();
  });
});
