//! OS credential vault (Windows Credential Manager via `keyring`, ADR-006).
//! The key is never returned to the WebView, never logged and never written to
//! SQLite, files, argv or environment.

use crate::security::is_plausible_openai_key;

/// The shipped application's identifier; also the vault service name. Only a build that runs
/// under this identifier, and is not the UI lab, may touch the user's stored key.
pub const PRODUCTION_IDENTIFIER: &str = "app.relay.desktop";
const SERVICE: &str = PRODUCTION_IDENTIFIER;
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

/// Why a process may or may not use the OS vault.
pub fn vault_allowed(identifier: &str, ui_lab: bool) -> bool {
    !ui_lab && identifier == PRODUCTION_IDENTIFIER
}

/// The store for this process: the OS vault for the shipped application, otherwise an empty one.
/// A different Tauri identifier alone is not a protection (the service name is fixed), and a UI
/// lab build is refused even under the production identifier.
pub fn store_for(identifier: &str, ui_lab: bool) -> std::sync::Arc<dyn CredentialStore> {
    if vault_allowed(identifier, ui_lab) {
        std::sync::Arc::new(OsCredentialStore)
    } else {
        std::sync::Arc::new(DisabledCredentialStore)
    }
}

/// Test and lab builds: holds no key, never opens the OS vault, and never pretends to save or
/// delete anything.
pub struct DisabledCredentialStore;

impl CredentialStore for DisabledCredentialStore {
    fn save(&self, _secret: &str) -> Result<(), VaultError> {
        Err(VaultError::Store)
    }

    fn load(&self) -> Result<Option<String>, VaultError> {
        Ok(None)
    }

    fn delete(&self) -> Result<(), VaultError> {
        Err(VaultError::Store)
    }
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
    fn only_the_shipped_application_may_open_the_vault() {
        assert!(vault_allowed(PRODUCTION_IDENTIFIER, false));
        assert!(!vault_allowed(PRODUCTION_IDENTIFIER, true), "UI lab");
        assert!(
            !vault_allowed("app.relay.csptest", false),
            "test identifier"
        );
        assert!(!vault_allowed("app.relay.csptest", true));
        assert!(!vault_allowed("", false));
    }

    #[test]
    fn disabled_store_holds_nothing_and_never_pretends_success() {
        for store in [
            store_for("app.relay.csptest", false),
            store_for(PRODUCTION_IDENTIFIER, true),
        ] {
            assert_eq!(store.load(), Ok(None));
            assert_eq!(
                store.save("sk-proj-abcdefghijklmnopqrstuvwxyz"),
                Err(VaultError::Store)
            );
            assert_eq!(store.delete(), Err(VaultError::Store));
        }
    }

    /// Runs only in `cargo test --features ui-lab`: the lab build cannot reach the vault even
    /// when it is configured with the production identifier.
    #[cfg(feature = "ui-lab")]
    #[test]
    fn ui_lab_build_is_refused_under_every_identifier() {
        assert!(!vault_allowed(
            PRODUCTION_IDENTIFIER,
            cfg!(feature = "ui-lab")
        ));
        let store = store_for(PRODUCTION_IDENTIFIER, cfg!(feature = "ui-lab"));
        assert_eq!(store.load(), Ok(None));
    }

    #[test]
    fn error_codes_are_stable_and_secret_free() {
        assert_eq!(VaultError::Format.code(), "KEY_FORMAT_INVALID");
        assert_eq!(VaultError::Store.code(), "CREDENTIAL_STORE_UNAVAILABLE");
    }
}
