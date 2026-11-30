//! The complete WebView -> Rust command surface (each one granted explicitly in
//! capabilities/main-window.json). Errors are short codes, never secrets or paths.

use crate::credentials::CredentialStore;
use crate::emotion_config::{self, EmotionConfig, Source};
use crate::sidecar::{EmotionLaunch, SidecarLaunch, StatusSnapshot, Supervisor};
use serde::Serialize;
use std::path::PathBuf;
use std::sync::Arc;
use tauri::State;

pub struct AppState {
    pub supervisor: Arc<Supervisor>,
    pub vault: Arc<dyn CredentialStore>,
    pub data_dir: PathBuf,
}

#[derive(Serialize)]
pub struct AppInfo {
    version: &'static str,
    host: &'static str,
    #[serde(rename = "emotionAllowed")]
    emotion_allowed: bool,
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

/// The local vehicle's description, or `None` when this installation has no model.
#[tauri::command]
pub fn vehicle_manifest(state: State<'_, AppState>) -> Result<Option<String>, String> {
    crate::vehicle::manifest(&state.data_dir).map_err(str::to_owned)
}

/// The model bytes, handed over IPC (no asset protocol, no CSP change).
#[tauri::command]
pub async fn vehicle_model(state: State<'_, AppState>) -> Result<tauri::ipc::Response, String> {
    let data_dir = state.data_dir.clone();
    tauri::async_runtime::spawn_blocking(move || crate::vehicle::model(&data_dir))
        .await
        .map_err(|_| "VEHICLE_UNREADABLE".to_owned())?
        .map(tauri::ipc::Response::new)
        .map_err(str::to_owned)
}

#[tauri::command]
pub fn app_info(app: tauri::AppHandle) -> AppInfo {
    AppInfo {
        version: env!("CARGO_PKG_VERSION"),
        host: "tauri",
        emotion_allowed: crate::emotion_allowed(&app.config().identifier),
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

/// Developer-only controls (external model folder / interpreter) are hidden from normal users.
/// Debug builds always have them; a release build only with `RELAY_DEVELOPER_UI=1`.
pub fn developer_mode() -> bool {
    cfg!(debug_assertions) || std::env::var("RELAY_DEVELOPER_UI").is_ok_and(|v| v == "1")
}

/// A saved external choice is honoured in developer mode only, so a stale developer setting can
/// never override the model that ships with the installer.
pub fn honoured_config(developer: bool, saved: &EmotionConfig) -> EmotionConfig {
    if developer {
        saved.clone()
    } else {
        EmotionConfig::default()
    }
}

/// What the sidecar should use right now. Normal users: the bundled model (zero configuration).
/// Developers: saved choice > `RELAY_EMOTION_MODEL_DIR` > bundled model.
pub fn resolve_emotion_launch(saved: &EmotionConfig, launch: &SidecarLaunch) -> EmotionLaunch {
    let saved = honoured_config(developer_mode(), saved);
    let (model_dir, _) =
        emotion_config::effective_model_dir(&saved, launch.emotion_model_dir.clone(), None);
    EmotionLaunch {
        model_dir,
        python: emotion_config::effective_python(&saved, launch.emotion_python.clone()),
    }
}

#[derive(Serialize)]
pub struct EmotionConfigView {
    /// What the user saved in Settings (null = nothing saved).
    model_dir: Option<String>,
    python: Option<String>,
    /// Where the folder the runtime will use comes from.
    source: Source,
    effective_model_dir: Option<String>,
    /// The installer carries the model (internal build): nothing for the user to configure.
    bundled: bool,
    /// Show the developer-only external model controls.
    developer_mode: bool,
}

fn view(state: &AppState) -> EmotionConfigView {
    let developer = developer_mode();
    let saved = emotion_config::load(&state.data_dir);
    let env = std::env::var_os("RELAY_EMOTION_MODEL_DIR").map(PathBuf::from);
    let bundled = crate::bundled_emotion_model_dir();
    let honoured = honoured_config(developer, &saved);
    let (effective, source) = emotion_config::effective_model_dir(&honoured, env, bundled.clone());
    EmotionConfigView {
        model_dir: if developer { saved.model_dir } else { None },
        python: if developer { saved.python } else { None },
        source,
        effective_model_dir: effective.map(|p| p.to_string_lossy().into_owned()),
        bundled: bundled.is_some(),
        developer_mode: developer,
    }
}

#[tauri::command]
pub fn emotion_config_get(state: State<'_, AppState>) -> EmotionConfigView {
    view(&state)
}

/// Native folder dialog. Returns the chosen path only; nothing is saved or run.
#[tauri::command]
pub async fn emotion_config_pick_model_dir() -> Result<Option<String>, String> {
    if !developer_mode() {
        return Err("EMOTION_DEV_ONLY".to_owned());
    }
    tauri::async_runtime::spawn_blocking(|| {
        rfd::FileDialog::new()
            .set_title("SER v5 model klasörünü seçin")
            .pick_folder()
            .map(|p| p.to_string_lossy().into_owned())
    })
    .await
    .map_err(|_| "EMOTION_PICKER_FAILED".to_owned())
}

#[tauri::command]
pub async fn emotion_config_pick_python() -> Result<Option<String>, String> {
    if !developer_mode() {
        return Err("EMOTION_DEV_ONLY".to_owned());
    }
    tauri::async_runtime::spawn_blocking(|| {
        rfd::FileDialog::new()
            .set_title("python.exe seçin (numpy, onnxruntime ve relay-runtime kurulu)")
            .add_filter("Python", &["exe"])
            .pick_file()
            .map(|p| p.to_string_lossy().into_owned())
    })
    .await
    .map_err(|_| "EMOTION_PICKER_FAILED".to_owned())
}

/// Validate, persist and apply (runtime restart). `None` clears that field.
#[tauri::command]
pub async fn emotion_config_save(
    state: State<'_, AppState>,
    model_dir: Option<String>,
    python: Option<String>,
) -> Result<EmotionConfigView, String> {
    if !developer_mode() {
        return Err("EMOTION_DEV_ONLY".to_owned());
    }
    let model = match model_dir.as_deref().filter(|s| !s.trim().is_empty()) {
        Some(raw) => {
            Some(emotion_config::validate_model_dir(raw).map_err(|e| e.code().to_owned())?)
        }
        None => None,
    };
    let interpreter = match python.as_deref().filter(|s| !s.trim().is_empty()) {
        Some(raw) => Some(emotion_config::validate_python(raw).map_err(|e| e.code().to_owned())?),
        None => None,
    };
    let config = EmotionConfig {
        model_dir: model.as_ref().map(|p| p.to_string_lossy().into_owned()),
        python: interpreter
            .as_ref()
            .map(|p| p.to_string_lossy().into_owned()),
    };
    emotion_config::save(&state.data_dir, &config)
        .map_err(|_| "EMOTION_CONFIG_WRITE_FAILED".to_owned())?;
    let env_model = std::env::var_os("RELAY_EMOTION_MODEL_DIR").map(PathBuf::from);
    let env_python = std::env::var_os("RELAY_EMOTION_PYTHON").map(PathBuf::from);
    let (effective, _) = emotion_config::effective_model_dir(&config, env_model, None);
    state.supervisor.set_emotion_launch(EmotionLaunch {
        model_dir: effective,
        python: emotion_config::effective_python(&config, env_python),
    });
    let supervisor = Arc::clone(&state.supervisor);
    tauri::async_runtime::spawn_blocking(move || {
        let _ = supervisor.restart(); // the new choice is read at bootstrap
    })
    .await
    .map_err(|_| "RUNTIME_RESTART_FAILED".to_owned())?;
    Ok(view(&state))
}

#[cfg(test)]
mod tests {
    use super::{honoured_config, runtime_sync, EmotionConfig, RuntimeSync};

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

    #[test]
    fn normal_users_ignore_a_saved_external_model_so_it_cannot_override_the_bundled_one() {
        let saved = EmotionConfig {
            model_dir: Some("C:/dev/model".into()),
            python: Some("C:/dev/python.exe".into()),
        };
        assert_eq!(honoured_config(false, &saved), EmotionConfig::default());
        assert_eq!(honoured_config(true, &saved), saved);
    }
}
