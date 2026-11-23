//! Small security primitives: OS-random session tokens and key format checks.

/// 32 bytes from the OS CSPRNG, hex encoded (64 chars). One per sidecar run.
pub fn new_session_token() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

/// Format-only plausibility check for an OpenAI key (no network call, no logging).
pub fn is_plausible_openai_key(secret: &str) -> bool {
    let Some(rest) = secret.strip_prefix("sk-") else {
        return false;
    };
    (20..=200).contains(&rest.len())
        && rest
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_64_hex_and_unique() {
        let a = new_session_token().unwrap();
        let b = new_session_token().unwrap();
        assert_eq!(a.len(), 64);
        assert!(a.bytes().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }

    #[test]
    fn key_format_checks() {
        assert!(is_plausible_openai_key(
            "sk-proj-abcdefghijklmnopqrstuvwxyz"
        ));
        assert!(!is_plausible_openai_key("sk-short"));
        assert!(!is_plausible_openai_key("pk-abcdefghijklmnopqrstuvwxyz"));
        assert!(!is_plausible_openai_key("sk-abcdefghijklmnopqrst uvwxyz"));
        assert!(!is_plausible_openai_key(
            "sk-abcdefghijklmnopqrstuvwxyz\n{\"type\":\"shutdown\"}"
        ));
    }
}
