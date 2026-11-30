import { describe, expect, it, vi } from "vitest";
import { isAllowedRuntimeUrl } from "./runtimeClient";
import { loadToken, signIn, socketUrl, storeToken, WebHostClient } from "./webHostClient";

const https = { protocol: "https:", host: "relay.example" };

describe("web host client", () => {
  it("only talks to the loopback sidecar or the page's own backend", () => {
    expect(isAllowedRuntimeUrl("ws://127.0.0.1:5000/", https)).toBe(true);
    expect(isAllowedRuntimeUrl("wss://relay.example/relay/ws", https)).toBe(true);
    expect(isAllowedRuntimeUrl("ws://relay.example/relay/ws", https)).toBe(false);
    expect(isAllowedRuntimeUrl("wss://evil.example/relay/ws", https)).toBe(false);
    expect(isAllowedRuntimeUrl("ws://relay.example/relay/ws", { protocol: "http:", host: "relay.example" })).toBe(false);
    expect(isAllowedRuntimeUrl("ws://localhost:8080/relay/ws", { protocol: "http:", host: "localhost:8080" })).toBe(true);
    expect(socketUrl("/relay/ws", https)).toBe("wss://relay.example/relay/ws");
  });

  it("keeps only a well-formed token, and forgets it when the sign-in is lost", () => {
    storeToken("not-a-token");
    expect(loadToken()).toBeNull();
    storeToken("a".repeat(64));
    expect(loadToken()).toBe("a".repeat(64));
    const out = vi.fn();
    new WebHostClient("a".repeat(64), out).sessionLost();
    expect(loadToken()).toBeNull();
    expect(out).toHaveBeenCalled();
  });

  it("offers no key screen and no emotion analysis", async () => {
    const host = new WebHostClient("a".repeat(64), () => undefined);
    await expect(host.saveCredential()).rejects.toThrow();
    expect((await host.appInfo()).emotionAllowed).toBe(false);
    expect((await host.runtimeConnection())?.url).toMatch(/\/relay\/ws$/);
  });

  it("reports why signing in failed without keeping the code", async () => {
    const sent: string[] = [];
    class Refusing {
      onopen: (() => void) | null = null;
      onmessage: ((m: MessageEvent) => void) | null = null;
      onclose: ((c: CloseEvent) => void) | null = null;
      constructor() {
        queueMicrotask(() => {
          this.onopen?.();
          this.onclose?.({ code: 4429 } as CloseEvent);
        });
      }
      send(data: string) {
        sent.push(data);
      }
      close() {}
    }
    expect(await signIn("secret-code", Refusing as unknown as typeof WebSocket)).toEqual({ error: "rate_limited" });
    expect(sent).toEqual([JSON.stringify({ code: "secret-code" })]);
    expect(window.sessionStorage.length).toBe(0);
  });
});
