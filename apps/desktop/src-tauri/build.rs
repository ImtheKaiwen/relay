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
        ]),
    ))
    .expect("failed to run tauri-build");
}
