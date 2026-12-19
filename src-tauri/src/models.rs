//! AI providers (SPEC 11). Each streams text for (system prompt, request text, JPEG screenshot).

use std::io::{BufRead, BufReader};
use std::sync::LazyLock;
use std::time::Duration;

use base64::Engine;
use deepdive_core::agent::{Model, ModelError};
use regex::Regex;
use serde_json::{json, Value};

/// name -> (default model, base URL, key variable)
pub const PROVIDERS: [(&str, &str, &str, &str); 7] = [
    ("Demo (no key)", "", "", ""),
    ("Claude", "claude-opus-5-5", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    ("OpenAI", "", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    ("OpenRouter", "", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    ("Gemini", "", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    ("Ollama (local)", "", "http://127.0.0.1:11434/v1", ""),
    (crate::claude_code::NAME, "", "", ""),
];

pub fn provider(name: &str) -> Option<(&'static str, &'static str, &'static str, &'static str)> {
    PROVIDERS.iter().find(|p| p.0 == name).copied()
}

/// These models take a server-side fallback when a safety classifier declines.
const FALLBACK: [&str; 6] =
    ["claude-fable-5-2", "claude-fable-5-1", "claude-fable-5", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"];
/// These refuse the effort setting.
static NO_EFFORT: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^claude-(haiku-4|sonnet-4-5|sonnet-4-[0-4]|opus-4-[0-4]|3)").unwrap());
static NOT_CHAT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)embed|whisper|tts|audio|realtime|transcribe|image|dall|moderation|sora|veo|imagen|aqa|babbage|davinci|search|guard")
        .unwrap()
});

const ANTHROPIC_VERSION: &str = "2026-10-21";

fn client(timeout: u64) -> reqwest::blocking::Client {
    reqwest::blocking::Client::builder()
        .connect_timeout(Duration::from_secs(20))
        .timeout(Duration::from_secs(timeout))
        .build()
        .expect("http client")
}

fn net(e: reqwest::Error) -> ModelError {
    ModelError {
        status: e.status().map(|s| s.as_u16()),
        network: e.is_connect() || e.is_timeout() || e.is_request(),
        message: e.to_string(),
    }
}

fn http(res: reqwest::blocking::Response) -> Result<reqwest::blocking::Response, ModelError> {
    let status = res.status();
    if status.is_success() {
        return Ok(res);
    }
    let body: String = res.text().unwrap_or_default().chars().take(300).collect();
    Err(ModelError { status: Some(status.as_u16()), network: false, message: format!("HTTP {}: {body}", status.as_u16()) })
}

/// Server-sent events -> each `data:` payload as JSON. `on` returns false to stop reading.
fn sse(res: reqwest::blocking::Response, on: &mut dyn FnMut(Value) -> Result<bool, ModelError>) -> Result<(), ModelError> {
    for line in BufReader::new(res).lines() {
        let line = line.map_err(|e| ModelError { network: true, message: e.to_string(), ..Default::default() })?;
        let Some(data) = line.strip_prefix("data:") else { continue };
        let data = data.trim();
        if data == "[DONE]" {
            break;
        }
        let Ok(event) = serde_json::from_str::<Value>(data) else { continue };
        if !on(event)? {
            break;
        }
    }
    Ok(())
}

pub struct Demo;

impl Model for Demo {
    fn stream(&self, system: &str, text: &str, _: &[u8], sink: &mut dyn FnMut(&str) -> bool) -> Result<(), ModelError> {
        let mut out = vec!["say This is the demo. I can see your screen, but I only pretend to understand it.\n"];
        if system.contains("Mode TEACH") {
            if text.contains("did that step") {
                out.push("say Nice work. That was the whole lesson.\ndone\n");
            } else {
                out.push("say First, click the spot I am pointing at.\npoint 200 200 \"click here\"\n");
            }
        } else if system.contains("Mode DO") {
            out.push("click 200 200 \"demo spot\"\ntype \"hello from Deepdive\"\n");
        } else {
            out.push("point 200 200 \"this spot\"\n");
        }
        for chunk in out {
            std::thread::sleep(Duration::from_millis(250));
            if !sink(chunk) {
                break;
            }
        }
        Ok(())
    }
}

pub struct Claude {
    pub model: String,
    pub key: String,
    pub base: String,
}

impl Model for Claude {
    fn stream(&self, system: &str, text: &str, jpeg: &[u8], sink: &mut dyn FnMut(&str) -> bool) -> Result<(), ModelError> {
        let image = base64::engine::general_purpose::STANDARD.encode(jpeg);
        let mut body = json!({
            "model": self.model,
            "max_tokens": 16000,
            "stream": true,
            "system": system,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}},
                {"type": "text", "text": text},
            ]}],
        });
        if !NO_EFFORT.is_match(&self.model) {
            body["output_config"] = json!({"effort": "low"}); // screen control wants fast replies
        }
        let mut req = client(180)
            .post(format!("{}/messages", self.base))
            .header("x-api-key", &self.key)
            .header("anthropic-version", ANTHROPIC_VERSION)
            .header("content-type", "application/json");
        if FALLBACK.contains(&self.model.as_str()) {
            // a safety refusal is retried on another model by the API
            body["fallbacks"] = json!("default");
            req = req.header("anthropic-beta", "server-side-fallback-2026-07-01");
        }
        let res = http(req.json(&body).send().map_err(net)?)?;
        let mut stop = String::new();
        sse(res, &mut |event| {
            match event["type"].as_str() {
                Some("content_block_delta") if event["delta"]["type"] == "text_delta" => {
                    return Ok(sink(event["delta"]["text"].as_str().unwrap_or("")));
                }
                Some("message_delta") => {
                    if let Some(s) = event["delta"]["stop_reason"].as_str() {
                        stop = s.to_string();
                    }
                }
                Some("error") => {
                    let msg = event["error"]["message"].as_str().unwrap_or("The reply broke off.").to_string();
                    let status = match event["error"]["type"].as_str() {
                        Some("overloaded_error" | "api_error") => Some(529),
                        Some("rate_limit_error") => Some(429),
                        _ => None,
                    };
                    return Err(ModelError { status, network: false, message: msg });
                }
                _ => {}
            }
            Ok(true)
        })?;
        match stop.as_str() {
            "refusal" => Err(ModelError::text("Claude declined this request.")),
            "max_tokens" => Err(ModelError::text("The reply was cut off.")),
            _ => Ok(()),
        }
    }
}

/// OpenAI, OpenRouter, Gemini, Ollama and other Chat Completions servers.
pub struct Compatible {
    pub model: String,
    pub base: String,
    pub key: String,
}

pub fn allowed_base(url: &str) -> bool {
    url.starts_with("https://") || url.starts_with("http://127.0.0.1:") || url.starts_with("http://localhost:")
}

impl Model for Compatible {
    fn stream(&self, system: &str, text: &str, jpeg: &[u8], sink: &mut dyn FnMut(&str) -> bool) -> Result<(), ModelError> {
        let url = format!("data:image/jpeg;base64,{}", base64::engine::general_purpose::STANDARD.encode(jpeg));
        let body = json!({"model": self.model, "stream": true, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": url}}]},
        ]});
        let mut req = client(120).post(format!("{}/chat/completions", self.base.trim_end_matches('/'))).json(&body);
        if !self.key.is_empty() {
            req = req.bearer_auth(&self.key);
        }
        let res = http(req.send().map_err(net)?)?;
        sse(res, &mut |event| {
            if let Some(err) = event.get("error") {
                return Err(ModelError::text(err.to_string().chars().take(300).collect::<String>()));
            }
            for choice in event["choices"].as_array().into_iter().flatten() {
                if let Some(chunk) = choice["delta"]["content"].as_str() {
                    if !chunk.is_empty() && !sink(chunk) {
                        return Ok(false);
                    }
                }
            }
            Ok(true)
        })
    }
}

/// The key to use: the one given, else the provider's environment variable.
pub fn key_or_env(provider: &str, key: &str) -> String {
    let key = key.trim();
    if !key.is_empty() {
        return key.to_string();
    }
    match self::provider(provider) {
        Some((_, _, _, env)) if !env.is_empty() => std::env::var(env).unwrap_or_default(),
        _ => String::new(),
    }
}

/// The model for these settings, or a plain explanation of what is missing.
pub fn make(provider: &str, model: &str, key: &str) -> Result<Box<dyn Model>, String> {
    let Some((name, default, base, env)) = self::provider(provider) else {
        return Err("Pick a provider in Settings.".into());
    };
    if name.starts_with("Demo") {
        return Ok(Box::new(Demo));
    }
    if crate::claude_code::is(name) {
        return Err("Claude Code works by itself: it is not a model Deepdive can call.".into());
    }
    let model = if model.trim().is_empty() { default.to_string() } else { model.trim().to_string() };
    if model.is_empty() {
        return Err(format!("Type a model name for {provider}."));
    }
    let key = key_or_env(provider, key);
    if !env.is_empty() && key.is_empty() {
        return Err(format!("Paste a key, or set {env}."));
    }
    if !allowed_base(base) {
        return Err("Use https, or http only for a server on this computer.".into());
    }
    if name == "Claude" {
        return Ok(Box::new(Claude { model, key, base: base.into() }));
    }
    Ok(Box::new(Compatible { model, base: base.into(), key }))
}

/// Names of the models a key can use, asked from the provider.
pub fn available(provider: &str, key: &str) -> Result<Vec<String>, ModelError> {
    let Some((name, _, base, env)) = self::provider(provider) else { return Ok(vec![]) };
    if name.starts_with("Demo") {
        return Ok(vec![]);
    }
    if crate::claude_code::is(name) {
        return Ok(["opus", "sonnet", "haiku"].map(String::from).to_vec()); // Claude Code knows which models these are
    }
    let key = key_or_env(provider, key);
    if !env.is_empty() && key.is_empty() && name != "OpenRouter" {
        return Err(ModelError::text("Paste your key first, then choose a model."));
    }
    let mut req = client(20).get(format!("{base}/models"));
    if name == "Claude" {
        req = req.query(&[("limit", "100")]).header("x-api-key", &key).header("anthropic-version", ANTHROPIC_VERSION);
    } else if !key.is_empty() {
        req = req.bearer_auth(&key);
    }
    let found: Value = http(req.send().map_err(net)?)?.json().map_err(net)?;
    let mut names: Vec<String> = vec![];
    for m in found["data"].as_array().into_iter().flatten() {
        let sees = m["architecture"]["input_modalities"].as_array();
        if let Some(sees) = sees {
            if !sees.iter().any(|s| s == "image") {
                continue; // it has to see the screen
            }
        }
        let id = m["id"].as_str().unwrap_or("").trim_start_matches("models/").to_string();
        if !id.is_empty() && (sees.is_some() || !NOT_CHAT.is_match(&id)) {
            names.push(id);
        }
    }
    names.sort();
    names.dedup();
    Ok(names)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn makes_the_right_model() {
        assert!(make("Demo (no key)", "", "").is_ok());
        assert_eq!(make("OpenAI", "", "k").err().as_deref(), Some("Type a model name for OpenAI."));
        std::env::remove_var("OPENROUTER_API_KEY");
        assert_eq!(make("OpenRouter", "x", "").err().as_deref(), Some("Paste a key, or set OPENROUTER_API_KEY."));
        assert!(make("Ollama (local)", "llava", "").is_ok());
        assert!(make("Nope", "", "").is_err());
    }

    #[test]
    fn effort_and_fallback_lists() {
        assert!(NO_EFFORT.is_match("claude-haiku-4-5"));
        assert!(!NO_EFFORT.is_match("claude-opus-5-5"));
        assert!(!NO_EFFORT.is_match("claude-opus-4-8"));
        assert!(!FALLBACK.contains(&"claude-haiku-5-5"));
        assert!(allowed_base("http://localhost:11434/v1") && !allowed_base("http://example.com"));
    }

    #[test]
    fn demo_replies_per_mode() {
        let mut got = String::new();
        Demo.stream("Mode DO", "", &[], &mut |c| {
            got.push_str(c);
            true
        })
        .unwrap();
        assert!(got.contains("click 200 200"));
    }
}
