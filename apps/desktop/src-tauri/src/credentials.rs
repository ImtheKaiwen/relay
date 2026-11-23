//! OS credential vault (Windows Credential Manager via `keyring`, ADR-006).
//! The key is never returned to the WebView, never logged and never written to
//! SQLite, files, argv or environment.

use crate::security::is_plausible_openai_key;

const SERVICE: &str = "app.relay.desktop";
const ACCOUNT: &str = "openai-api-key";

#[derive(Debug, PartialEq, Eq, thiserror::Error)]
pub enum VaultError {
    #[error("KEY_FORMAT_INVALID")]
    Format,
    #[error("CREDENTIAL_STORE_UNAVAILABLE")]
    Store,
}

impl VaultError {
    pub fn code(&self) -> String {
        self.to_string()
    }
}

pub trait CredentialStore: Send + Sync {
    fn save(&self, secret: &str) -> Result<(), VaultError>;
    fn load(&self) -> Result<Option<String>, VaultError>;
    fn delete(&self) -> Result<(), VaultError>;
}

pub struct OsCredentialStore;

impl OsCredentialStore {
    fn entry() -> Result<keyring::Entry, VaultError> {
        keyring::Entry::new(SERVICE, ACCOUNT).map_err(|_| VaultError::Store)
    }
}

impl CredentialStore for OsCredentialStore {
    fn save(&self, secret: &str) -> Result<(), VaultError> {
        let secret = secret.trim();
        if !is_plausible_openai_key(secret) {
            return Err(VaultError::Format);
        }
        Self::entry()?
            .set_password(secret)
            .map_err(|_| VaultError::Store)
    }

    fn load(&self) -> Result<Option<String>, VaultError> {
        match Self::entry()?.get_password() {
            Ok(secret) => Ok(Some(secret)),
            Err(keyring::Error::NoEntry) => Ok(None),
            Err(_) => Err(VaultError::Store),
        }
    }

    fn delete(&self) -> Result<(), VaultError> {
        match Self::entry()?.delete_credential() {
            Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
            Err(_) => Err(VaultError::Store),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mock_vault_round_trip_and_format_guard() {
        keyring::set_default_credential_builder(keyring::mock::default_credential_builder());
        let store = OsCredentialStore;
        assert_eq!(store.save("not-a-key"), Err(VaultError::Format));
        assert_eq!(
            store.save("sk-abc\n{\"type\":\"shutdown\"}"),
            Err(VaultError::Format),
            "control-channel injection attempt rejected"
        );
        // The mock builder creates independent entries per Entry::new, so only the
        // format guard and error mapping are asserted here; the Windows backend is
        // exercised by the manual smoke test documented in 07.
        assert!(store.save("sk-proj-abcdefghijklmnopqrstuvwxyz").is_ok());
        assert!(store.delete().is_ok());
    }

    #[test]
    fn error_codes_are_stable_and_secret_free() {
        assert_eq!(VaultError::Format.code(), "KEY_FORMAT_INVALID");
        assert_eq!(VaultError::Store.code(), "CREDENTIAL_STORE_UNAVAILABLE");
    }
}
