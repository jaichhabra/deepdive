//! settings.json (SPEC 18). Unknown keys and wrongly-typed values fall back to the default.

use std::path::Path;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::store;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Shortcut {
    pub mode: String,
    pub text: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Settings {
    pub provider: String,
    pub model: String,
    pub live_model: String,
    pub remember_key: bool,
    pub mode: String,
    /// Really click and type
    pub live: bool,
    /// Ask before every action
    pub ask: bool,
    pub background: bool,
    pub blocked: String,
    pub share_only: String,
    pub instructions: String,
    pub speak: bool,
    pub wake: bool,
    pub wake_phrase: String,
    pub buddy: String,
    pub history: bool,
    pub shortcuts: Vec<Shortcut>,
    /// Allow actions in a call
    pub call_trust: bool,
    /// The browser the user named last
    pub browser: String,
    pub onboarded: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            provider: "Demo (no key)".into(),
            model: String::new(),
            live_model: String::new(),
            remember_key: false,
            mode: "ask".into(),
            live: false,
            ask: true,
            background: false,
            blocked: String::new(),
            share_only: String::new(),
            instructions: String::new(),
            speak: false,
            wake: false,
            wake_phrase: "Hey Deepy".into(),
            buddy: "glass".into(),
            history: true,
            shortcuts: vec![],
            call_trust: true,
            browser: String::new(),
            onboarded: false,
        }
    }
}

pub const MODES: [&str; 3] = ["ask", "teach", "do"];

/// Only well-formed ones, without repeats.
pub fn clean_shortcuts(items: &[Value]) -> Vec<Shortcut> {
    let mut kept: Vec<Shortcut> = vec![];
    for i in items {
        let mode = i.get("mode").and_then(Value::as_str).unwrap_or("");
        let text = i.get("text").and_then(Value::as_str).unwrap_or("").trim();
        if MODES.contains(&mode) && !text.is_empty() {
            let one = Shortcut { mode: mode.into(), text: text.chars().take(500).collect() };
            if !kept.contains(&one) {
                kept.push(one);
            }
        }
    }
    kept.truncate(30);
    kept
}

fn same_kind(a: &Value, b: &Value) -> bool {
    matches!((a, b), (Value::Bool(_), Value::Bool(_)) | (Value::String(_), Value::String(_)) | (Value::Array(_), Value::Array(_)))
}

impl Settings {
    /// Apply the changes whose name and type are known; the rest are ignored. Returns the names applied.
    pub fn merge(&mut self, changes: &Map<String, Value>) -> Vec<String> {
        let mut current = match serde_json::to_value(&*self) {
            Ok(Value::Object(m)) => m,
            _ => return vec![],
        };
        let mut applied = vec![];
        for (k, v) in changes {
            if let Some(old) = current.get(k) {
                if same_kind(old, v) {
                    let v = if k == "shortcuts" {
                        serde_json::to_value(clean_shortcuts(v.as_array().map(Vec::as_slice).unwrap_or(&[]))).unwrap()
                    } else {
                        v.clone()
                    };
                    current.insert(k.clone(), v);
                    applied.push(k.clone());
                }
            }
        }
        if let Ok(s) = serde_json::from_value::<Settings>(Value::Object(current)) {
            *self = s;
        }
        if !MODES.contains(&self.mode.as_str()) {
            self.mode = "ask".into();
        }
        self.wake_phrase = self.wake_phrase.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(40).collect();
        if self.wake_phrase.is_empty() {
            self.wake_phrase = Settings::default().wake_phrase;
        }
        self.instructions = self.instructions.chars().take(4000).collect();
        applied
    }

    pub fn load(path: &Path) -> Self {
        let mut s = Settings::default();
        if let Some(Value::Object(saved)) = store::read(path).and_then(|t| serde_json::from_str(&t).ok()) {
            s.merge(&saved);
        }
        s
    }

    pub fn save(&self, path: &Path) -> std::io::Result<()> {
        store::keep(path, &serde_json::to_string_pretty(self).unwrap_or_default())
    }

    pub fn to_map(&self) -> Map<String, Value> {
        match serde_json::to_value(self) {
            Ok(Value::Object(m)) => m,
            _ => Map::new(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn wrong_types_fall_back() {
        let mut s = Settings::default();
        let changes = json!({"live": "yes", "ask": false, "unknown": 1, "mode": "fly", "model": "m",
            "shortcuts": [{"mode": "do", "text": " a "}, {"mode": "do", "text": "a"}, {"mode": "x", "text": "b"}, 3]});
        let applied = s.merge(changes.as_object().unwrap());
        assert!(!s.live && !s.ask);
        assert_eq!(s.mode, "ask");
        assert_eq!(s.model, "m");
        assert_eq!(s.shortcuts, vec![Shortcut { mode: "do".into(), text: "a".into() }]);
        assert!(!applied.contains(&"live".to_string()));
    }

    #[test]
    fn loads_and_saves() {
        let dir = std::env::temp_dir().join(format!("dd-set-{}", std::process::id()));
        let path = dir.join("settings.json");
        assert_eq!(Settings::load(&path), Settings::default());
        let mut s = Settings { wake_phrase: "  hey   you ".into(), ..Default::default() };
        s.merge(&Map::new());
        assert_eq!(s.wake_phrase, "hey you");
        s.save(&path).unwrap();
        assert_eq!(Settings::load(&path), s);
        std::fs::write(&path, "[1,2]").unwrap();
        assert_eq!(Settings::load(&path), Settings::default());
        let _ = std::fs::remove_dir_all(dir);
    }
}
