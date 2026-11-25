import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import {
  type CredentialStatus,
  type DesktopHostClient,
  MockHostClient,
} from "../../shared/api/hostClient";
import { ApiKeySetup } from "./ApiKeySetup";

const FAKE_KEY = "sk-" + "t".repeat(48); // fake test value

function host(save: CredentialStatus, configured = false): DesktopHostClient {
  const base = new MockHostClient();
  return Object.assign(base, {
    credentialStatus: () => Promise.resolve({ configured }),
    saveCredential: vi.fn().mockResolvedValue(save),
    deleteCredential: vi.fn().mockResolvedValue({ configured: false, runtime: "synced" } satisfies CredentialStatus),
  });
}

async function enterKey() {
  await userEvent.type(screen.getByPlaceholderText("sk-…"), FAKE_KEY);
  await userEvent.click(screen.getByRole("button", { name: "Kaydet" }));
}

describe("ApiKeySetup credential lifecycle", () => {
  it("reports the host answer to the parent so the catalog can be refreshed", async () => {
    const onDone = vi.fn();
    render(<ApiKeySetup host={host({ configured: true, runtime: "synced" })} onDone={onDone} />);
    await enterKey();
    await waitFor(() => {
      expect(onDone).toHaveBeenCalledWith({ configured: true, runtime: "synced" });
    });
    expect(screen.getByPlaceholderText<HTMLInputElement>("sk-…").value).toBe(""); // never kept
  });

  it("does not claim the key is active when the sidecar did not acknowledge it", async () => {
    const onRestart = vi.fn();
    render(
      <ApiKeySetup
        host={host({ configured: true, runtime: "failed" })}
        onDone={vi.fn()}
        onRestartRuntime={onRestart}
        runtimeActive={false}
      />,
    );
    await enterKey();
    await screen.findByRole("alert");
    expect(screen.getByTestId("key-status").textContent).toMatch(/etkin değil/);
    expect(screen.queryByText(/çalışma ortamında etkin/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Çalışma ortamını yeniden başlat" }));
    expect(onRestart).toHaveBeenCalled();
  });

  it("says 'active' only when the runtime's own catalog confirms the key", async () => {
    const { rerender } = render(
      <ApiKeySetup host={host({ configured: true, runtime: "synced" }, true)} onDone={vi.fn()} runtimeActive={false} />,
    );
    await waitFor(() => {
      expect(screen.getByTestId("key-status").textContent).toMatch(/henüz doğrulamadı/);
    });
    rerender(
      <ApiKeySetup host={host({ configured: true, runtime: "synced" }, true)} onDone={vi.fn()} runtimeActive />,
    );
    expect(screen.getByTestId("key-status").textContent).toMatch(/çalışma ortamında etkin/);
  });

  it("explains that a key saved while the runtime is down waits for start", async () => {
    render(<ApiKeySetup host={host({ configured: true, runtime: "pending_start" })} onDone={vi.fn()} />);
    await enterKey();
    await waitFor(() => {
      expect(screen.getByTestId("key-status").textContent).toMatch(/bağlanınca etkinleşecek/);
    });
  });

  it("deleting the key notifies the parent and surfaces a failed hand-over", async () => {
    const h = host({ configured: true, runtime: "synced" }, true);
    (h.deleteCredential as ReturnType<typeof vi.fn>).mockResolvedValue({ configured: false, runtime: "failed" });
    const onDone = vi.fn();
    render(<ApiKeySetup host={h} onDone={onDone} onRestartRuntime={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Anahtarı sil" }));
    await waitFor(() => {
      expect(onDone).toHaveBeenCalledWith({ configured: false, runtime: "failed" });
    });
    expect((await screen.findByRole("alert")).textContent).toMatch(/yeniden başlatın/);
  });

  it("rejects a malformed key without calling the host", async () => {
    const save = vi.fn();
    const h = Object.assign(host({ configured: true, runtime: "synced" }), { saveCredential: save });
    render(<ApiKeySetup host={h} onDone={vi.fn()} />);
    await userEvent.type(screen.getByPlaceholderText("sk-…"), "not-a-key");
    await userEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/biçimi geçersiz/);
    expect(save).not.toHaveBeenCalled();
  });
});
