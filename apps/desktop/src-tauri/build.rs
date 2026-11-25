fn main() {
    // Declaring the app's commands generates one ACL permission per command, so a
    // window can only invoke the commands its capability file explicitly grants.
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "app_info",
            "runtime_status",
            "runtime_connection",
            "runtime_restart",
            "credential_status",
            "credential_save",
            "credential_delete",
            "emotion_config_get",
            "emotion_config_pick_model_dir",
            "emotion_config_pick_python",
            "emotion_config_save",
        ]),
    ))
    .expect("failed to run tauri-build");
}
