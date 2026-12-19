//! What went wrong with a provider, and what to do about it, in plain words (SPEC 11).

use crate::agent::ModelError;

/// "Ollama (local)" -> "Ollama"
pub fn short_name(provider: &str) -> &str {
    provider.split(" (").next().unwrap_or(provider)
}

pub fn explain(e: &ModelError, provider: &str) -> String {
    let name = short_name(provider);
    let lower = e.message.to_lowercase();
    match e.status {
        Some(401 | 403) => return format!("{name} didn't accept the key. Check it in Settings, or paste a new one."),
        Some(402) => return format!("The {name} account is out of credit. Add some on their website, then try again."),
        Some(404) => return format!("{name} doesn't know that model. Choose another in Settings."),
        Some(429) => {
            return format!("{name} says this key has reached its limit. Wait a minute, or check the credit on your account.")
        }
        Some(s) if s >= 500 => return format!("{name} is having trouble right now. Try again in a minute."),
        _ => {}
    }
    if e.network {
        if name == "Ollama" {
            return "Ollama isn't answering. Start it on this computer, then try again.".into();
        }
        return format!("{name} can't be reached. Check your internet connection, then try again.");
    }
    if lower.contains("credit balance") {
        return format!("The {name} account is out of credit. Add some on their website, then try again.");
    }
    e.message.clone()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn http(code: u16) -> ModelError {
        ModelError { status: Some(code), ..Default::default() }
    }

    #[test]
    fn plain_words() {
        assert_eq!(explain(&http(401), "Claude"), "Claude didn't accept the key. Check it in Settings, or paste a new one.");
        assert!(explain(&http(402), "OpenAI").contains("out of credit"));
        assert!(explain(&http(404), "Gemini").contains("doesn't know that model"));
        assert!(explain(&http(429), "OpenRouter").contains("reached its limit"));
        assert!(explain(&http(503), "Claude").contains("having trouble"));
        let net = ModelError { network: true, ..Default::default() };
        assert_eq!(explain(&net, "Ollama (local)"), "Ollama isn't answering. Start it on this computer, then try again.");
        assert!(explain(&net, "OpenAI").contains("can't be reached"));
        assert!(explain(&ModelError::text("Your credit balance is too low"), "Claude").contains("out of credit"));
        assert_eq!(explain(&ModelError::text("Claude declined this request."), "Claude"), "Claude declined this request.");
    }
}
