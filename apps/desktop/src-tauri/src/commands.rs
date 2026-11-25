//! The complete WebView -> Rust command surface (each one granted explicitly in
//! capabilities/main-window.json). Errors are short codes, never secrets or paths.

use crate::credentials::CredentialStore;
use crate::sidecar::{StatusSnapshot, Supervisor};
use serde::Serialize;
use std::sync::Arc;
use tauri::State;

pub struct AppState {
    pub supervisor: Arc<Supervisor>,
    pub vault: Arc<dyn CredentialStore>,
}

#[derive(Serialize)]
pub struct AppInfo {
    version: &'static str,
    host: &'static str,
}

#[derive(Serialize)]
pub struct RuntimeConnection {
    port: u16,
    token: String,
}

/// How the running sidecar learned about a credential change.
#[derive(Serialize, Clone, Copy, PartialEq, Eq, Debug)]
#[serde(rename_all = "snake_case")]
pub enum RuntimeSync {
    /// The sidecar acknowledged the change.
    Synced,
    /// No sidecar connection right now; the host forwards the stored key when it starts.
    PendingStart,
    /// A sidecar is running but did not acknowledge the change (timeout/protocol/write error).
    Failed,
}

#[derive(Serialize)]
pub struct CredentialStatus {
    configured: bool,
    /// Vault state and runtime state are separate: "configured" never implies "active".
    runtime: RuntimeSync,
}

/// Map the outcome of handing a credential change to the sidecar.
fn runtime_sync(connected: bool, outcome: impl FnOnce() -> Result<(), String>) -> RuntimeSync {
    if !connected {
        return RuntimeSync::PendingStart;
    }
    match outcome() {
        Ok(()) => RuntimeSync::Synced,
        Err(_) => RuntimeSync::Failed,
    }
}

#[tauri::command]
pub fn app_info() -> AppInfo {
    AppInfo {
        version: env!("CARGO_PKG_VERSION"),
        host: "tauri",
    }
}

#[tauri::command]
pub fn runtime_status(state: State<'_, AppState>) -> StatusSnapshot {
    state.supervisor.status()
}

/// Per-run loopback port + WS token for the trusted main window (04 §4).
#[tauri::command]
pub fn runtime_connection(state: State<'_, AppState>) -> Option<RuntimeConnection> {
    state
        .supervisor
        .connection()
        .map(|(port, token)| RuntimeConnection { port, token })
}

#[tauri::command]
pub async fn runtime_restart(state: State<'_, AppState>) -> Result<StatusSnapshot, String> {
    let supervisor = Arc::clone(&state.supervisor);
    tauri::async_runtime::spawn_blocking(move || {
        let _ = supervisor.restart();
        supervisor.status()
    })
    .await
    .map_err(|_| "RUNTIME_RESTART_FAILED".to_owned())
}

#[tauri::command]
pub fn credential_status(state: State<'_, AppState>) -> Result<CredentialStatus, String> {
    let configured = state.vault.load().map_err(|e| e.code())?.is_some();
    // Runtime state is reported by the save/delete calls and by the catalog the UI receives.
    Ok(CredentialStatus {
        configured,
        runtime: RuntimeSync::PendingStart,
    })
}

#[tauri::command]
pub async fn credential_save(
    state: State<'_, AppState>,
    secret: String,
) -> Result<CredentialStatus, String> {
    let vault = Arc::clone(&state.vault);
    let supervisor = Arc::clone(&state.supervisor);
    tauri::async_runtime::spawn_blocking(move || {
        let trimmed = secret.trim();
        vault.save(trimmed).map_err(|e| e.code())?;
        // Hand over to a running sidecar and report whether it really acknowledged; otherwise it
        // is forwarded on next start. A failed hand-over is surfaced, never reported as active.
        let runtime = runtime_sync(supervisor.connection().is_some(), || {
            supervisor.set_credential(trimmed)
        });
        Ok(CredentialStatus {
            configured: true,
            runtime,
        })
    })
    .await
    .map_err(|_| "CREDENTIAL_STORE_UNAVAILABLE".to_owned())?
}

#[tauri::command]
pub async fn credential_delete(state: State<'_, AppState>) -> Result<CredentialStatus, String> {
    let vault = Arc::clone(&state.vault);
    let supervisor = Arc::clone(&state.supervisor);
    tauri::async_runtime::spawn_blocking(move || {
        vault.delete().map_err(|e| e.code())?;
        let runtime = runtime_sync(supervisor.connection().is_some(), || {
            supervisor.clear_credential()
        });
        Ok(CredentialStatus {
            configured: false,
            runtime,
        })
    })
    .await
    .map_err(|_| "CREDENTIAL_STORE_UNAVAILABLE".to_owned())?
}

#[cfg(test)]
mod tests {
    use super::{runtime_sync, RuntimeSync};

    #[test]
    fn acknowledged_handover_is_synced() {
        assert_eq!(runtime_sync(true, || Ok(())), RuntimeSync::Synced);
    }

    #[test]
    fn failed_handover_is_never_reported_as_active() {
        for code in ["RUNTIME_TIMEOUT", "RUNTIME_UNAVAILABLE", "RUNTIME_PROTOCOL"] {
            assert_eq!(
                runtime_sync(true, || Err(code.to_owned())),
                RuntimeSync::Failed
            );
        }
    }

    #[test]
    fn without_a_running_sidecar_the_key_waits_for_start_and_nothing_is_sent() {
        let mut called = false;
        let state = runtime_sync(false, || {
            called = true;
            Ok(())
        });
        assert_eq!(state, RuntimeSync::PendingStart);
        assert!(!called);
    }

    #[test]
    fn status_serialises_runtime_state_without_any_secret_field() {
        let json = serde_json::to_string(&super::CredentialStatus {
            configured: true,
            runtime: RuntimeSync::Failed,
        })
        .unwrap();
        assert_eq!(json, r#"{"configured":true,"runtime":"failed"}"#);
    }
}
