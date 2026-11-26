fn main() {
    // A frontend built as the UI lab must never be paired with the full host: that host would
    // read the user's stored API key and start the runtime with it. Fail the build instead.
    println!("cargo:rerun-if-env-changed=VITE_UI_LAB");
    let lab_frontend = std::env::var("VITE_UI_LAB").is_ok_and(|v| v == "1");
    assert!(
        !lab_frontend || std::env::var_os("CARGO_FEATURE_UI_LAB").is_some(),
        "VITE_UI_LAB=1 requires `--features ui-lab` (the isolated host without the credential vault)"
    );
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
            "vehicle_manifest",
            "vehicle_model",
        ]),
    ))
    .expect("failed to run tauri-build");
}
