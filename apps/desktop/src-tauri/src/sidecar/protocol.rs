//! `relay-control/1` messages (packages/contracts/schemas/v1/control.schema.json).
//!
//! Host -> runtime messages are serialised here; runtime -> host lines are parsed
//! strictly (`deny_unknown_fields`). The secret-bearing message has a redacting
//! `Debug` impl so it can never be logged by accident.

use serde::{Deserialize, Serialize};
use std::fmt;

pub const PROTOCOL: &str = "relay-control/1";
pub const MAX_LINE_BYTES: usize = 16 * 1024;

#[derive(Serialize)]
#[serde(tag = "type")]
pub enum HostMessage<'a> {
    #[serde(rename = "bootstrap")]
    Bootstrap {
        protocol: &'static str,
        ws_token: &'a str,
        data_dir: &'a str,
        allowed_origins: &'a [String],
        allow_live: bool,
        emotion_dev_preview: bool,
        emotion_allowed: bool,
        #[serde(skip_serializing_if = "Option::is_none")]
        emotion_model_dir: Option<&'a str>,
        #[serde(skip_serializing_if = "Option::is_none")]
        emotion_python: Option<&'a str>,
    },
    #[serde(rename = "health")]
    Health { id: u64 },
    #[serde(rename = "credential.set")]
    CredentialSet {
        id: u64,
        provider: &'static str,
        secret: &'a str,
    },
    #[serde(rename = "credential.clear")]
    CredentialClear { id: u64 },
    #[serde(rename = "shutdown")]
    Shutdown { id: u64 },
}

impl fmt::Debug for HostMessage<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            HostMessage::Bootstrap { .. } => f.write_str("Bootstrap { ws_token: [REDACTED], .. }"),
            HostMessage::Health { id } => write!(f, "Health {{ id: {id} }}"),
            HostMessage::CredentialSet { id, .. } => {
                write!(f, "CredentialSet {{ id: {id}, secret: [REDACTED] }}")
            }
            HostMessage::CredentialClear { id } => write!(f, "CredentialClear {{ id: {id} }}"),
            HostMessage::Shutdown { id } => write!(f, "Shutdown {{ id: {id} }}"),
        }
    }
}

impl HostMessage<'_> {
    pub fn to_line(&self) -> String {
        let mut line = serde_json::to_string(self).expect("host message serialises");
        line.push('\n');
        line
    }
}

#[derive(Debug, Deserialize, PartialEq)]
#[serde(tag = "type", deny_unknown_fields)]
pub enum RuntimeMessage {
    #[serde(rename = "ready")]
    Ready {
        protocol: String,
        port: u16,
        pid: u32,
        runtime_version: String,
    },
    #[serde(rename = "health.result")]
    HealthResult { id: u64, health: serde_json::Value },
    #[serde(rename = "ack")]
    Ack {
        id: Option<u64>,
        ok: bool,
        error: Option<String>,
    },
    #[serde(rename = "fatal")]
    Fatal { code: String },
}

#[derive(Debug, thiserror::Error, PartialEq)]
pub enum ProtocolError {
    #[error("line too long")]
    TooLong,
    #[error("invalid message")]
    Invalid,
    #[error("unsupported protocol")]
    Protocol,
}

pub fn parse_runtime_line(line: &str) -> Result<RuntimeMessage, ProtocolError> {
    if line.len() > MAX_LINE_BYTES {
        return Err(ProtocolError::TooLong);
    }
    let message: RuntimeMessage =
        serde_json::from_str(line.trim_end()).map_err(|_| ProtocolError::Invalid)?;
    match &message {
        RuntimeMessage::Ready { protocol, port, .. } => {
            if protocol != PROTOCOL {
                return Err(ProtocolError::Protocol);
            }
            if *port == 0 {
                return Err(ProtocolError::Invalid);
            }
        }
        RuntimeMessage::Fatal { code } if code.len() > 64 => return Err(ProtocolError::Invalid),
        _ => {}
    }
    Ok(message)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn fixtures(validity: &str) -> Vec<(String, serde_json::Value)> {
        let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../../packages/contracts/fixtures/v1/control")
            .join(validity);
        let mut out = Vec::new();
        for entry in std::fs::read_dir(&dir).expect("fixture dir") {
            let path = entry.expect("entry").path();
            let text = std::fs::read_to_string(&path).expect("fixture");
            out.push((
                path.file_name().unwrap().to_string_lossy().into_owned(),
                serde_json::from_str(&text).expect("json"),
            ));
        }
        assert!(!out.is_empty());
        out
    }

    const RUNTIME_TYPES: [&str; 4] = ["ready", "health.result", "ack", "fatal"];

    #[test]
    fn valid_runtime_fixtures_parse() {
        for (name, value) in fixtures("valid") {
            let kind = value["type"].as_str().unwrap().to_owned();
            if RUNTIME_TYPES.contains(&kind.as_str()) {
                assert!(parse_runtime_line(&value.to_string()).is_ok(), "{name}");
            }
        }
    }

    #[test]
    fn invalid_runtime_fixtures_are_rejected() {
        for (name, value) in fixtures("invalid") {
            let kind = value["type"].as_str().unwrap_or_default().to_owned();
            if RUNTIME_TYPES.contains(&kind.as_str()) {
                assert!(parse_runtime_line(&value.to_string()).is_err(), "{name}");
            }
        }
    }

    #[test]
    fn host_messages_match_valid_fixtures() {
        let origins = vec!["http://tauri.localhost".to_owned()];
        let token = "a".repeat(64);
        let bootstrap = HostMessage::Bootstrap {
            protocol: PROTOCOL,
            ws_token: &token,
            data_dir: "C:/Users/demo/AppData/Roaming/relay",
            allowed_origins: &origins,
            allow_live: false,
            emotion_dev_preview: false,
            emotion_allowed: false,
            emotion_model_dir: None,
            emotion_python: None,
        };
        let fixture = fixtures("valid")
            .into_iter()
            .find(|(n, _)| n == "bootstrap.json")
            .unwrap()
            .1;
        let produced: serde_json::Value = serde_json::from_str(&bootstrap.to_line()).unwrap();
        assert_eq!(produced, fixture);
        let health: serde_json::Value =
            serde_json::from_str(&HostMessage::Health { id: 1 }.to_line()).unwrap();
        assert_eq!(health, serde_json::json!({"type": "health", "id": 1}));
    }

    #[test]
    fn unknown_fields_and_oversize_lines_are_rejected() {
        assert_eq!(
            parse_runtime_line(r#"{"type":"fatal","code":"X","extra":1}"#),
            Err(ProtocolError::Invalid)
        );
        assert_eq!(
            parse_runtime_line(&"x".repeat(MAX_LINE_BYTES + 1)),
            Err(ProtocolError::TooLong)
        );
        assert_eq!(
            parse_runtime_line(
                r#"{"type":"ready","protocol":"relay-control/9","port":5,"pid":1,"runtime_version":"x"}"#
            ),
            Err(ProtocolError::Protocol)
        );
    }

    #[test]
    fn debug_output_never_contains_secrets() {
        let secret = "sk-should-never-be-printed-123456";
        let message = HostMessage::CredentialSet {
            id: 3,
            provider: "openai",
            secret,
        };
        assert!(!format!("{message:?}").contains(secret));
        let token = "b".repeat(64);
        let origins: Vec<String> = vec![];
        let bootstrap = HostMessage::Bootstrap {
            protocol: PROTOCOL,
            ws_token: &token,
            data_dir: "x",
            allowed_origins: &origins,
            allow_live: false,
            emotion_dev_preview: false,
            emotion_allowed: false,
            emotion_model_dir: None,
            emotion_python: None,
        };
        assert!(!format!("{bootstrap:?}").contains(&token));
    }
}
