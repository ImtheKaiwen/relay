//! Relay desktop host (Tauri 2). Owns: sidecar lifecycle, credential vault,
//! IPC security. Does not own: LLM tool loop, audio inference, provider wire
//! formats (02 §3).

mod commands;
mod credentials;
mod emotion_config;
mod security;
mod sidecar;

use commands::AppState;
use credentials::{CredentialStore, OsCredentialStore};
use sidecar::{SidecarLaunch, Supervisor};
use std::path::PathBuf;
use std::sync::Arc;
use tauri::{Manager, RunEvent};

const RELEASE_ORIGINS: [&str; 3] = [
    "http://tauri.localhost",
    "https://tauri.localhost",
    "tauri://localhost",
];

fn launch_config(data_dir: PathBuf) -> SidecarLaunch {
    let mut allowed_origins: Vec<String> =
        RELEASE_ORIGINS.iter().map(|s| (*s).to_owned()).collect();
    // Live (paid) providers may be offered to the user; every live session still needs
    // an API key, explicit per-session cost consent, a duration limit and the runtime's
    // per-run budget. RELAY_DISABLE_LIVE=1 is an operator kill switch.
    let allow_live = !std::env::var("RELAY_DISABLE_LIVE").is_ok_and(|v| v == "1");
    let emotion_dev_preview = cfg!(debug_assertions)
        && std::env::var("RELAY_EMOTION_DEV_PREVIEW").is_ok_and(|v| v == "1");

    if cfg!(debug_assertions) {
        // Development: repo-local virtualenv interpreter (never the user's global Python
        // in packaged builds). The Vite dev origin is allowed only in debug builds.
        allowed_origins.push("http://localhost:1420".to_owned());
        let runtime_dir =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../services/relay-runtime");
        let default_python = if cfg!(windows) {
            runtime_dir.join(".venv/Scripts/python.exe")
        } else {
            runtime_dir.join(".venv/bin/python")
        };
        let program =
            std::env::var_os("RELAY_RUNTIME_PYTHON").map_or(default_python, PathBuf::from);
        return SidecarLaunch {
            program,
            args: vec!["-m".into(), "relay_runtime".into()],
            cwd: Some(runtime_dir),
            data_dir,
            allowed_origins,
            allow_live,
            emotion_dev_preview,
            emotion_model_dir: std::env::var_os("RELAY_EMOTION_MODEL_DIR").map(PathBuf::from),
            emotion_python: std::env::var_os("RELAY_EMOTION_PYTHON").map(PathBuf::from),
        };
    }

    // Packaged: PyInstaller onedir sidecar shipped as a bundle resource in
    // <install dir>/relay-runtime/. The path is derived only from the running
    // executable (never from env/args/cwd), so the host never launches a sidecar
    // from an unexpected location; a missing file surfaces as SIDECAR_START_FAILED.
    let exe_dir = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(PathBuf::from))
        .unwrap_or_default();
    let sidecar_dir = exe_dir.join("relay-runtime");
    SidecarLaunch {
        program: packaged_sidecar_path(&exe_dir),
        args: vec![],
        cwd: Some(sidecar_dir),
        data_dir,
        allowed_origins,
        allow_live,
        emotion_dev_preview: false,
        // In-house/local testing: RELAY_EMOTION_MODEL_DIR may point at an external model folder.
        // The runtime still verifies every file against reviewed SHA-256 hashes before use, and
        // nothing is bundled or uploaded. Without it, the bundled resource folder (if any) is used.
        emotion_model_dir: std::env::var_os("RELAY_EMOTION_MODEL_DIR")
            .map(PathBuf::from)
            .or_else(|| packaged_emotion_model_dir(&exe_dir)),
        emotion_python: std::env::var_os("RELAY_EMOTION_PYTHON").map(PathBuf::from),
    }
}

/// Emotion model bundled as an installer resource (`<install dir>/models/emotion/ser_v5_runtime`).
/// Only the in-house "internal" installer contains it; the default (CI) installer ships without it.
/// The runtime verifies every file against reviewed SHA-256 hashes before the folder is used.
pub(crate) fn packaged_emotion_model_dir(exe_dir: &std::path::Path) -> Option<PathBuf> {
    let dir = exe_dir
        .join("models")
        .join("emotion")
        .join("ser_v5_runtime");
    dir.is_dir().then_some(dir)
}

/// The bundled model folder next to the running executable, if this installer carries one.
pub(crate) fn bundled_emotion_model_dir() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    packaged_emotion_model_dir(exe.parent()?)
}

/// Expected location of the packaged sidecar relative to the host executable.
fn packaged_sidecar_path(exe_dir: &std::path::Path) -> PathBuf {
    let name = if cfg!(windows) {
        "relay-runtime.exe"
    } else {
        "relay-runtime"
    };
    exe_dir.join("relay-runtime").join(name)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        // Must be first: a second launch focuses the existing window instead of
        // starting a second sidecar (T-002).
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            let data_dir = app.path().app_data_dir()?;
            std::fs::create_dir_all(&data_dir)?;
            let vault: Arc<dyn CredentialStore> = Arc::new(OsCredentialStore);
            let source = Arc::clone(&vault);
            let launch = launch_config(data_dir.clone());
            let supervisor = Supervisor::new(
                launch.clone(),
                Box::new(move || source.load().ok().flatten()),
            );
            // A choice saved in Settings (model folder / interpreter) survives restarts and wins
            // over the developer environment variables.
            supervisor.set_emotion_launch(commands::resolve_emotion_launch(
                &emotion_config::load(&data_dir),
                &launch,
            ));
            app.manage(AppState {
                supervisor: Arc::clone(&supervisor),
                vault,
                data_dir,
            });
            // Never block the window on sidecar readiness (06 §3).
            std::thread::spawn(move || {
                let _ = supervisor.start();
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::app_info,
            commands::runtime_status,
            commands::runtime_connection,
            commands::runtime_restart,
            commands::credential_status,
            commands::credential_save,
            commands::credential_delete,
            commands::emotion_config_get,
            commands::emotion_config_pick_model_dir,
            commands::emotion_config_pick_python,
            commands::emotion_config_save,
        ])
        .build(tauri::generate_context!())
        .expect("failed to build Relay");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            handle.state::<AppState>().supervisor.stop();
        }
    });
}

#[cfg(test)]
mod tests {
    use super::packaged_sidecar_path;
    use std::path::Path;

    #[test]
    fn packaged_sidecar_is_resolved_inside_the_install_dir() {
        let base = Path::new("C:/Users/u/AppData/Local/Relay");
        let path = packaged_sidecar_path(base);
        assert!(path.starts_with(base));
        assert!(
            path.ends_with(Path::new("relay-runtime").join(if cfg!(windows) {
                "relay-runtime.exe"
            } else {
                "relay-runtime"
            }))
        );
    }
}
