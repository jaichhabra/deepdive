//! API keys, only in the OS credential store: service "deepdive", account = provider name (SPEC 11).
//! Never written to Deepdive's files, never logged.

const SERVICE: &str = "deepdive";

fn entry(provider: &str) -> Option<keyring::Entry> {
    keyring::Entry::new(SERVICE, provider).ok()
}

pub fn get(provider: &str) -> String {
    entry(provider).and_then(|e| e.get_password().ok()).unwrap_or_default()
}

pub fn set(provider: &str, key: &str) {
    if let Some(e) = entry(provider) {
        let _ = e.set_password(key);
    }
}

pub fn delete(provider: &str) {
    if let Some(e) = entry(provider) {
        let _ = e.delete_credential();
    }
}

/// For --uninstall: every provider's entry.
pub fn delete_all() {
    for p in crate::models::PROVIDERS {
        delete(p.0);
    }
}
