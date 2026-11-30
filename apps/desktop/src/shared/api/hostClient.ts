/**
 * DesktopHostClient: the only place the UI talks to the Rust host (02 §5).
 * Components never call `invoke()` directly. The API key travels UI -> Rust once
 * (credential_save) and is never returned by any command (06 §4).
 */
import { parseManifest, type VehicleAsset } from "@relay/vehicle";
import { invoke } from "@tauri-apps/api/core";

export type RuntimeLifecycle = "starting" | "healthy" | "restarting" | "failed" | "stopped";

export interface RuntimeStatus {
  state: RuntimeLifecycle;
  restarts: number;
  last_error_code: string | null;
}

export interface RuntimeConnection {
  port: number;
  token: string;
  /** Web build only: the same-origin socket of the backend. */
  url?: string;
}

/** Vault state and runtime state are separate: stored never implies active. */
export type RuntimeSyncState = "synced" | "pending_start" | "failed";

export interface CredentialStatus {
  configured: boolean;
  runtime?: RuntimeSyncState;
}

export interface EmotionConfigView {
  /** What was saved in Settings (null = nothing saved). */
  model_dir: string | null;
  python: string | null;
  source: "saved" | "env" | "resource" | "none";
  effective_model_dir: string | null;
  /** This installer carries the emotion model (internal build): nothing to configure. */
  bundled: boolean;
  /** Developer-only external model controls are available. */
  developer_mode: boolean;
}

export interface AppInfo {
  version: string;
  host: "tauri" | "mock" | "web";
  /** Deployment policy: emotion inference may be offered at all. */
  emotionAllowed?: boolean;
}

export interface DesktopHostClient {
  readonly kind: "tauri" | "mock" | "web";
  /** Web build: the backend no longer accepts this sign-in. */
  sessionLost?(): void;
  /** Web build: end this sign-in. */
  signOut?(): void;
  appInfo(): Promise<AppInfo>;
  runtimeStatus(): Promise<RuntimeStatus>;
  runtimeConnection(): Promise<RuntimeConnection | null>;
  restartRuntime(): Promise<RuntimeStatus>;
  credentialStatus(): Promise<CredentialStatus>;
  saveCredential(secret: string): Promise<CredentialStatus>;
  deleteCredential(): Promise<CredentialStatus>;
  emotionConfig(): Promise<EmotionConfigView>;
  /** Native folder dialog; resolves to the chosen path or null when cancelled. Saves nothing. */
  pickEmotionModelDir(): Promise<string | null>;
  pickEmotionPython(): Promise<string | null>;
  /** Validates, persists and applies (restarts the runtime). null clears a field. */
  saveEmotionConfig(modelDir: string | null, python: string | null): Promise<EmotionConfigView>;
  /** The local 3D vehicle, or null when this installation has none. */
  vehicleModel(): Promise<VehicleAsset | null>;
}

export class HostError extends Error {
  constructor(readonly code: string) {
    super(code);
    this.name = "HostError";
  }
}

function toHostError(error: unknown): HostError {
  if (typeof error === "string" && /^[A-Z_]{3,48}$/.test(error)) return new HostError(error);
  return new HostError("HOST_COMMAND_FAILED");
}

export class TauriHostClient implements DesktopHostClient {
  readonly kind = "tauri" as const;

  private async call<T>(command: string, args?: Record<string, unknown>): Promise<T> {
    try {
      return await invoke<T>(command, args);
    } catch (error) {
      throw toHostError(error);
    }
  }

  appInfo(): Promise<AppInfo> {
    return this.call<AppInfo>("app_info");
  }
  runtimeStatus(): Promise<RuntimeStatus> {
    return this.call<RuntimeStatus>("runtime_status");
  }
  runtimeConnection(): Promise<RuntimeConnection | null> {
    return this.call<RuntimeConnection | null>("runtime_connection");
  }
  restartRuntime(): Promise<RuntimeStatus> {
    return this.call<RuntimeStatus>("runtime_restart");
  }
  credentialStatus(): Promise<CredentialStatus> {
    return this.call<CredentialStatus>("credential_status");
  }
  saveCredential(secret: string): Promise<CredentialStatus> {
    return this.call<CredentialStatus>("credential_save", { secret });
  }
  deleteCredential(): Promise<CredentialStatus> {
    return this.call<CredentialStatus>("credential_delete");
  }
  emotionConfig(): Promise<EmotionConfigView> {
    return this.call<EmotionConfigView>("emotion_config_get");
  }
  pickEmotionModelDir(): Promise<string | null> {
    return this.call<string | null>("emotion_config_pick_model_dir");
  }
  pickEmotionPython(): Promise<string | null> {
    return this.call<string | null>("emotion_config_pick_python");
  }
  saveEmotionConfig(modelDir: string | null, python: string | null): Promise<EmotionConfigView> {
    return this.call<EmotionConfigView>("emotion_config_save", { modelDir, python });
  }

  async vehicleModel(): Promise<VehicleAsset | null> {
    const manifest = await this.call<string | null>("vehicle_manifest");
    if (manifest === null) return null;
    const parsed = parseManifest(manifest);
    return { manifest: parsed, glb: await this.call<ArrayBuffer>("vehicle_model") };
  }
}

/**
 * Browser-only preview host (`pnpm dev` without Tauri). Clearly labelled in the UI.
 * It never stores the key anywhere: only a boolean lives in memory.
 */
export class MockHostClient implements DesktopHostClient {
  readonly kind = "mock" as const;
  private configured = false;

  vehicleModel(): Promise<VehicleAsset | null> {
    return Promise.resolve(null);
  }

  appInfo(): Promise<AppInfo> {
    return Promise.resolve({ version: "0.1.0-dev.0", host: "mock", emotionAllowed: true });
  }
  runtimeStatus(): Promise<RuntimeStatus> {
    return Promise.resolve({ state: "stopped", restarts: 0, last_error_code: "MOCK_HOST" });
  }
  runtimeConnection(): Promise<RuntimeConnection | null> {
    return Promise.resolve(null);
  }
  restartRuntime(): Promise<RuntimeStatus> {
    return this.runtimeStatus();
  }
  credentialStatus(): Promise<CredentialStatus> {
    return Promise.resolve({ configured: this.configured });
  }
  saveCredential(secret: string): Promise<CredentialStatus> {
    if (!isPlausibleOpenAiKey(secret)) return Promise.reject(new HostError("KEY_FORMAT_INVALID"));
    this.configured = true;
    return Promise.resolve({ configured: true, runtime: "pending_start" });
  }
  deleteCredential(): Promise<CredentialStatus> {
    this.configured = false;
    return Promise.resolve({ configured: false });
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
}

/** Format-only check (no network). Live key validation is not implemented in WP-01. */
export function isPlausibleOpenAiKey(secret: string): boolean {
  return /^sk-[A-Za-z0-9_-]{20,200}$/.test(secret.trim());
}

export function createHostClient(): DesktopHostClient {
  const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  return isTauri ? new TauriHostClient() : new MockHostClient();
}
