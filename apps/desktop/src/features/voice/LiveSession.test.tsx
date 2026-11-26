import { render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { useTheme } from "@relay/ui";
import type { RuntimeController } from "../../app/useRuntime";
import type { RuntimeClient } from "../../shared/api/runtimeClient";
import { LiveSession } from "./LiveSession";
import { initialLiveState, type LiveState } from "./sessionReducer";

function controller(state: Partial<LiveState>, request = vi.fn().mockResolvedValue({ ok: true })) {
  const setAudioHandler = vi.fn();
  const client = { request, sendAudio: vi.fn() } as unknown as RuntimeClient;
  const runtime = {
    state: { ...initialLiveState, connection: "open", ...state },
    dispatch: vi.fn(),
    getClient: () => client,
    setAudioHandler,
  } as unknown as RuntimeController;
  return { runtime, request, setAudioHandler };
}

const model = { providerId: "fake-scripted", modelId: "fake-scripted-v1" };
const active = { sessionId: "ses-1", sessionState: "listening" as const };

describe("LiveSession after the logic/presentation split", () => {
  it("keeps one audio handler across re-renders and theme changes, and releases it on unmount", () => {
    const { runtime, setAudioHandler } = controller(active);
    const view = render(<LiveSession runtime={runtime} model={model} />);
    const theme = renderHook(({ value }: { value: "light" | "dark" }) => useTheme(value), {
      initialProps: { value: "light" },
    });
    theme.rerender({ value: "dark" });
    view.rerender(<LiveSession runtime={{ ...runtime }} model={model} />);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(setAudioHandler).toHaveBeenCalledTimes(1);
    view.unmount();
    expect(setAudioHandler).toHaveBeenLastCalledWith(null);
  });

  it("sends the approval decision with the exact parameter hash", async () => {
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
    const { runtime, request } = controller({ ...active, approvals: [approval] });
    render(<LiveSession runtime={runtime} model={model} />);
    await userEvent.click(screen.getByRole("button", { name: "Yalnız bu kez izin ver" }));
    expect(request).toHaveBeenCalledWith("approval.respond", {
      approval_id: "apr-1",
      decision: "approve",
      params_hash: "a".repeat(64),
    });
  });

  it("starts, interrupts and stops through the runtime only", async () => {
    const idle = controller({});
    const view = render(<LiveSession runtime={idle.runtime} model={model} />);
    await userEvent.click(screen.getByRole("button", { name: "Oturumu başlat" }));
    expect(idle.request).toHaveBeenCalledWith("session.start", {
      provider_id: "fake-scripted",
      model_id: "fake-scripted-v1",
    });
    view.unmount();

    const live = controller(active);
    render(<LiveSession runtime={live.runtime} model={model} />);
    await userEvent.click(screen.getByRole("button", { name: "Sözünü kes" }));
    await userEvent.click(screen.getByRole("button", { name: "Oturumu bitir" }));
    expect(live.request).toHaveBeenCalledWith("session.interrupt", {});
    expect(live.request).toHaveBeenCalledWith("session.stop", {});
  });
});
