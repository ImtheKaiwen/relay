//! Local emotion model configuration (WP-04.1): which model folder and which Python the worker uses.
//!
//! Security model: only non-secret paths are stored. Nothing here executes anything. The folder is
//! checked for the expected structure here and verified file-by-file against the reviewed SHA-256 list
//! by the runtime when emotion is switched on. The picker is a native OS dialog, so the WebView can
//! never name an arbitrary path on its own, and `save` re-validates whatever it is given.

use serde::{Deserialize, Serialize};
use std::path::{Component, Path, PathBuf};

pub const CONFIG_FILE: &str = "emotion-config.json";

/// Files whose presence marks a plausible SER v5 runtime folder (hashes are checked by the runtime).
const REQUIRED_FILES: [&str; 3] = [
    "models/model_emb_int8.onnx",
    "models/silero_vad.onnx",
    "ser/runtime/engine.py",
];

#[derive(Serialize, Deserialize, Default, Clone, PartialEq, Eq, Debug)]
pub struct EmotionConfig {
    pub model_dir: Option<String>,
    pub python: Option<String>,
}

#[derive(Debug, PartialEq, Eq)]
pub enum ConfigError {
    NotAbsolute,
    NotFound,
    NotDirectory,
    NotAFile,
    NotPython,
    MissingModelFiles,
}

impl ConfigError {
    pub fn code(&self) -> &'static str {
        match self {
            Self::NotAbsolute => "EMOTION_PATH_NOT_ABSOLUTE",
            Self::NotFound => "EMOTION_PATH_NOT_FOUND",
            Self::NotDirectory => "EMOTION_PATH_NOT_DIRECTORY",
            Self::NotAFile => "EMOTION_PATH_NOT_FILE",
            Self::NotPython => "EMOTION_PYTHON_INVALID",
            Self::MissingModelFiles => "EMOTION_MODEL_FILES_MISSING",
        }
    }
}

fn clean(path: &Path) -> PathBuf {
    // canonicalize() yields \\?\C:\... on Windows; keep the ordinary form for display and Python.
    let text = path.to_string_lossy();
    text.strip_prefix(r"\\?\")
        .map_or_else(|| path.to_path_buf(), PathBuf::from)
}

fn absolute_without_traversal(raw: &str) -> Result<PathBuf, ConfigError> {
    let path = PathBuf::from(raw.trim());
    if !path.is_absolute() || path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(ConfigError::NotAbsolute);
    }
    Ok(path)
}

/// Structure check only; the runtime hash-verifies every file before using the folder.
pub fn validate_model_dir(raw: &str) -> Result<PathBuf, ConfigError> {
    let path = absolute_without_traversal(raw)?;
    if !path.exists() {
        return Err(ConfigError::NotFound);
    }
    if !path.is_dir() {
        return Err(ConfigError::NotDirectory);
    }
    let canonical = path.canonicalize().map_err(|_| ConfigError::NotFound)?;
    if !REQUIRED_FILES.iter().all(|f| canonical.join(f).is_file()) {
        return Err(ConfigError::MissingModelFiles);
    }
    Ok(clean(&canonical))
}

/// A Python interpreter executable (it is not run here; the runtime starts it for the worker only).
pub fn validate_python(raw: &str) -> Result<PathBuf, ConfigError> {
    let path = absolute_without_traversal(raw)?;
    if !path.exists() {
        return Err(ConfigError::NotFound);
    }
    if !path.is_file() {
        return Err(ConfigError::NotAFile);
    }
    let name = path
        .file_name()
        .map(|n| n.to_string_lossy().to_ascii_lowercase())
        .unwrap_or_default();
    let ok = if cfg!(windows) {
        name == "python.exe" || name == "pythonw.exe"
    } else {
        name.starts_with("python")
    };
    if !ok {
        return Err(ConfigError::NotPython);
    }
    let canonical = path.canonicalize().map_err(|_| ConfigError::NotFound)?;
    Ok(clean(&canonical))
}

pub fn load(dir: &Path) -> EmotionConfig {
    std::fs::read_to_string(dir.join(CONFIG_FILE))
        .ok()
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default()
}

/// Atomic write (temp file + rename) so a crash never leaves a half-written config.
pub fn save(dir: &Path, config: &EmotionConfig) -> std::io::Result<()> {
    let final_path = dir.join(CONFIG_FILE);
    let temp = dir.join(format!("{CONFIG_FILE}.tmp"));
    std::fs::write(&temp, serde_json::to_vec_pretty(config)?)?;
    std::fs::rename(&temp, &final_path)
}

#[derive(Debug, PartialEq, Eq, Clone, Copy, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Source {
    Saved,
    Env,
    Resource,
    None,
}

/// Saved choice wins, then the developer environment variable, then a bundled resource folder.
pub fn effective_model_dir(
    saved: &EmotionConfig,
    env_dir: Option<PathBuf>,
    resource: Option<PathBuf>,
) -> (Option<PathBuf>, Source) {
    if let Some(dir) = saved.model_dir.as_deref().filter(|d| Path::new(d).is_dir()) {
        return (Some(PathBuf::from(dir)), Source::Saved);
    }
    if let Some(dir) = env_dir {
        return (Some(dir), Source::Env);
    }
    if let Some(dir) = resource {
        return (Some(dir), Source::Resource);
    }
    (None, Source::None)
}

pub fn effective_python(saved: &EmotionConfig, env_python: Option<PathBuf>) -> Option<PathBuf> {
    saved
        .python
        .as_deref()
        .filter(|p| Path::new(p).is_file())
        .map(PathBuf::from)
        .or(env_python)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    fn fake_model(root: &Path) {
        for f in REQUIRED_FILES {
            let p = root.join(f);
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            fs::write(p, b"x").unwrap();
        }
    }

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("relay-emotion-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn accepts_a_folder_with_the_expected_structure() {
        let dir = temp("ok");
        fake_model(&dir);
        let got = validate_model_dir(dir.to_str().unwrap()).unwrap();
        assert!(got.join("models/silero_vad.onnx").is_file());
    }

    #[test]
    fn rejects_relative_traversal_missing_file_and_wrong_folder() {
        assert_eq!(
            validate_model_dir("models").unwrap_err(),
            ConfigError::NotAbsolute
        );
        let dir = temp("bad");
        let traversal = format!("{}/../x", dir.display());
        assert_eq!(
            validate_model_dir(&traversal).unwrap_err(),
            ConfigError::NotAbsolute
        );
        assert_eq!(
            validate_model_dir(dir.join("nope").to_str().unwrap()).unwrap_err(),
            ConfigError::NotFound
        );
        assert_eq!(
            validate_model_dir(dir.to_str().unwrap()).unwrap_err(),
            ConfigError::MissingModelFiles
        );
        let file = dir.join("a.txt");
        fs::write(&file, b"x").unwrap();
        assert_eq!(
            validate_model_dir(file.to_str().unwrap()).unwrap_err(),
            ConfigError::NotDirectory
        );
    }

    #[test]
    fn python_must_be_an_interpreter_file() {
        let dir = temp("py");
        let exe = dir.join(if cfg!(windows) {
            "python.exe"
        } else {
            "python3"
        });
        fs::write(&exe, b"x").unwrap();
        assert!(validate_python(exe.to_str().unwrap()).is_ok());
        let other = dir.join("evil.exe");
        fs::write(&other, b"x").unwrap();
        assert_eq!(
            validate_python(other.to_str().unwrap()).unwrap_err(),
            ConfigError::NotPython
        );
        assert_eq!(
            validate_python(dir.to_str().unwrap()).unwrap_err(),
            ConfigError::NotAFile
        );
        assert_eq!(
            validate_python("python.exe").unwrap_err(),
            ConfigError::NotAbsolute
        );
    }

    #[test]
    fn config_round_trips_and_survives_corruption() {
        let dir = temp("cfg");
        assert_eq!(load(&dir), EmotionConfig::default());
        let cfg = EmotionConfig {
            model_dir: Some("C:/m".into()),
            python: Some("C:/p/python.exe".into()),
        };
        save(&dir, &cfg).unwrap();
        assert_eq!(load(&dir), cfg);
        fs::write(dir.join(CONFIG_FILE), b"{not json").unwrap();
        assert_eq!(load(&dir), EmotionConfig::default()); // never a crash
        assert!(!dir.join(format!("{CONFIG_FILE}.tmp")).exists());
    }

    #[test]
    fn saved_beats_env_beats_resource_and_stale_saved_paths_are_ignored() {
        let dir = temp("prio");
        let saved = EmotionConfig {
            model_dir: Some(dir.to_string_lossy().into_owned()),
            python: None,
        };
        let (path, source) = effective_model_dir(&saved, Some("E".into()), Some("R".into()));
        assert_eq!((path, source), (Some(dir.clone()), Source::Saved));
        let stale = EmotionConfig {
            model_dir: Some(dir.join("gone").to_string_lossy().into_owned()),
            python: None,
        };
        assert_eq!(
            effective_model_dir(&stale, Some("E".into()), Some("R".into())).1,
            Source::Env
        );
        assert_eq!(
            effective_model_dir(&stale, None, Some("R".into())).1,
            Source::Resource
        );
        assert_eq!(effective_model_dir(&stale, None, None).1, Source::None);
    }
}
