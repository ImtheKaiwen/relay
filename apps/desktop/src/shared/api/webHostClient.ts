/**
 * The browser build's host: the same UI against the multi-user web backend.
 *
 * There is no native host here. The OpenAI key lives on the server and is never sent to the
 * browser, so the key screens do not exist; the only secret in this page is the short-lived
 * sign-in token, kept for this tab alone.
 */
import { parseManifest, type VehicleAsset } from "@relay/vehicle";
import {
  type AppInfo,
  type CredentialStatus,
  type DesktopHostClient,
  type EmotionConfigView,
  HostError,
  type RuntimeConnection,
  type RuntimeStatus,
} from "./hostClient";

const TOKEN_KEY = "relay.web.token";
const LOGIN_TIMEOUT_MS = 8000;

export function socketUrl(path: string, page: { protocol: string; host: string } = window.location): string {
  return `${page.protocol === "https:" ? "wss:" : "ws:"}//${page.host}${path}`;
}

export function loadToken(): string | null {
  try {
    const token = window.sessionStorage.getItem(TOKEN_KEY);
    return token && /^[0-9a-f]{64}$/.test(token) ? token : null;
  } catch {
    return null;
  }
}

export function storeToken(token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
    else window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: signing in again after a reload */
  }
}

export type SignInResult = { token: string } | { error: "refused" | "rate_limited" | "unreachable" };

/** Exchanges an access code for a token. The code is not kept anywhere. */
export function signIn(code: string, Impl: typeof WebSocket = WebSocket): Promise<SignInResult> {
  return new Promise((resolve) => {
    const socket = new Impl(socketUrl("/relay/login"));
    const timer = window.setTimeout(() => {
      resolve({ error: "unreachable" });
      socket.close();
    }, LOGIN_TIMEOUT_MS);
    const done = (result: SignInResult) => {
      window.clearTimeout(timer);
      resolve(result);
    };
    socket.onopen = () => {
      socket.send(JSON.stringify({ code }));
    };
    socket.onmessage = (message: MessageEvent) => {
      try {
        const data = JSON.parse(String(message.data)) as { token?: unknown };
        if (typeof data.token === "string") done({ token: data.token });
      } catch {
        done({ error: "unreachable" });
      }
    };
    socket.onclose = (event: CloseEvent) => {
      done({ error: event.code === 4401 ? "refused" : event.code === 4429 ? "rate_limited" : "unreachable" });
    };
  });
}

const RUNNING: RuntimeStatus = { state: "healthy", restarts: 0, last_error_code: null };

export class WebHostClient implements DesktopHostClient {
  readonly kind = "web" as const;

  constructor(
    private readonly token: string,
    private readonly onSignedOut: () => void,
  ) {}

  appInfo(): Promise<AppInfo> {
    return Promise.resolve({ version: "web", host: "web", emotionAllowed: false });
  }
  runtimeStatus(): Promise<RuntimeStatus> {
    return Promise.resolve(RUNNING);
  }
  runtimeConnection(): Promise<RuntimeConnection | null> {
    return Promise.resolve({ port: 0, token: this.token, url: socketUrl("/relay/ws") });
  }
  restartRuntime(): Promise<RuntimeStatus> {
    return Promise.resolve(RUNNING);
  }
  credentialStatus(): Promise<CredentialStatus> {
    // The server's key; whether live use is possible comes from the catalog.
    return Promise.resolve({ configured: true, runtime: "synced" });
  }
  saveCredential(): Promise<CredentialStatus> {
    return Promise.reject(new HostError("HOST_COMMAND_FAILED"));
  }
  deleteCredential(): Promise<CredentialStatus> {
    return Promise.reject(new HostError("HOST_COMMAND_FAILED"));
  }
  emotionConfig(): Promise<EmotionConfigView> {
    return Promise.resolve({
      model_dir: null,
      python: null,
      source: "none",
      effective_model_dir: null,
      bundled: false,
      developer_mode: false,
    });
  }
  pickEmotionModelDir(): Promise<string | null> {
    return Promise.resolve(null);
  }
  pickEmotionPython(): Promise<string | null> {
    return Promise.resolve(null);
  }
  saveEmotionConfig(): Promise<EmotionConfigView> {
    return Promise.reject(new HostError("HOST_COMMAND_FAILED"));
  }

  async vehicleModel(): Promise<VehicleAsset | null> {
    const get = (path: string) => fetch(path, { headers: { Authorization: `Bearer ${this.token}` }, cache: "no-store" });
    const manifest = await get("/relay/vehicle/manifest");
    if (manifest.status === 404) return null;
    if (!manifest.ok) throw new HostError("HOST_COMMAND_FAILED");
    const parsed = parseManifest(await manifest.text());
    const model = await get("/relay/vehicle/model");
    if (!model.ok) throw new HostError("HOST_COMMAND_FAILED");
    return { manifest: parsed, glb: await model.arrayBuffer() };
  }

  sessionLost(): void {
    storeToken(null);
    this.onSignedOut();
  }

  signOut(): void {
    const socket = new WebSocket(socketUrl("/relay/login"));
    socket.onopen = () => {
      socket.send(JSON.stringify({ logout: this.token }));
    };
    this.sessionLost();
  }
}
