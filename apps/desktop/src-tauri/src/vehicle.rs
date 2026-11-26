//! The user's local 3D vehicle: `<app data>/vehicle/vehicle.json` and `vehicle.glb`.
//!
//! The model is not part of the app or the installer (its rights are not verified). The WebView
//! gets the two files' contents and nothing else: there is no path argument, symbolic links are
//! refused and sizes are bounded. A missing model is a normal state, not an error.

use std::fs;
use std::path::{Path, PathBuf};

const DIRECTORY: &str = "vehicle";
const MANIFEST: &str = "vehicle.json";
const MODEL: &str = "vehicle.glb";
const MAX_MANIFEST_BYTES: u64 = 64 * 1024;
const MAX_MODEL_BYTES: u64 = 64 * 1024 * 1024;

fn read_bounded(path: &Path, limit: u64) -> Result<Option<Vec<u8>>, &'static str> {
    let meta = match fs::symlink_metadata(path) {
        Ok(meta) => meta,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(_) => return Err("VEHICLE_UNREADABLE"),
    };
    if !meta.is_file() {
        return Err("VEHICLE_NOT_A_FILE");
    }
    if meta.len() > limit {
        return Err("VEHICLE_TOO_LARGE");
    }
    fs::read(path).map(Some).map_err(|_| "VEHICLE_UNREADABLE")
}

fn file(data_dir: &Path, name: &str) -> PathBuf {
    data_dir.join(DIRECTORY).join(name)
}

pub fn manifest(data_dir: &Path) -> Result<Option<String>, &'static str> {
    read_bounded(&file(data_dir, MANIFEST), MAX_MANIFEST_BYTES)?
        .map(|bytes| String::from_utf8(bytes).map_err(|_| "VEHICLE_MANIFEST_NOT_TEXT"))
        .transpose()
}

pub fn model(data_dir: &Path) -> Result<Vec<u8>, &'static str> {
    read_bounded(&file(data_dir, MODEL), MAX_MODEL_BYTES)?.ok_or("VEHICLE_MODEL_MISSING")
}

#[cfg(test)]
mod tests {
    use super::{manifest, model, MAX_MANIFEST_BYTES};
    use std::fs;
    use std::path::PathBuf;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("relay-vehicle-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("vehicle")).expect("scratch dir");
        dir
    }

    #[test]
    fn a_missing_model_is_not_an_error_for_the_manifest() {
        let dir = scratch("missing");
        assert_eq!(manifest(&dir), Ok(None));
        assert_eq!(model(&dir), Err("VEHICLE_MODEL_MISSING"));
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn only_the_two_fixed_files_are_read_and_their_size_is_bounded() {
        let dir = scratch("bounded");
        fs::write(dir.join("vehicle/vehicle.json"), "{}").expect("write");
        fs::write(dir.join("vehicle/vehicle.glb"), [1_u8, 2, 3]).expect("write");
        assert_eq!(manifest(&dir), Ok(Some("{}".to_owned())));
        assert_eq!(model(&dir), Ok(vec![1, 2, 3]));
        let big = vec![b' '; usize::try_from(MAX_MANIFEST_BYTES).expect("fits") + 1];
        fs::write(dir.join("vehicle/vehicle.json"), big).expect("write");
        assert_eq!(manifest(&dir), Err("VEHICLE_TOO_LARGE"));
        fs::remove_file(dir.join("vehicle/vehicle.glb")).expect("remove");
        fs::create_dir(dir.join("vehicle/vehicle.glb")).expect("dir");
        assert_eq!(model(&dir), Err("VEHICLE_NOT_A_FILE"));
        let _ = fs::remove_dir_all(dir);
    }
}
