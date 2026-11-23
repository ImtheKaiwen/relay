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

#[derive(Serialize)]
pub struct CredentialStatus {
    configured: bool,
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
    Ok(CredentialStatus { configured })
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
        // Hand over to a running sidecar; otherwise it is forwarded on next start.
        if supervisor.connection().is_some() {
            let _ = supervisor.set_credential(trimmed);
        }
        Ok(CredentialStatus { configured: true })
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
        if supervisor.connection().is_some() {
            let _ = supervisor.clear_credential();
        }
        Ok(CredentialStatus { configured: false })
    })
    .await
    .map_err(|_| "CREDENTIAL_STORE_UNAVAILABLE".to_owned())?
}
