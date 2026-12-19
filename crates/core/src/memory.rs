//! Notes the user asked it to remember (saved), and this session's conversation (not saved). SPEC 9.

use std::path::PathBuf;
use std::sync::LazyLock;

use regex::Regex;

use crate::store;

pub const NOTES_LIMIT: usize = 50;
const TURNS: usize = 6;
const ANSWER_CHARS: usize = 600;

static FOR_APP: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?is)^remember (?:for|in|when using) ([^:\n]{2,30}): *(.+)$").unwrap());
static PLAIN: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?is)^remember (?:that )?(.+)$").unwrap());
static FORGET: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)^forget everything\.?$").unwrap());
static NOTE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?s)^\[([^\]]+)\] (.+)$").unwrap());
static APP_NAME: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\s|\.exe$").unwrap());

#[derive(Default)]
pub struct Memory {
    path: Option<PathBuf>,
    pub facts: Vec<String>,
    pub turns: Vec<(String, String)>,
}

fn cap<T>(v: &mut Vec<T>, n: usize) {
    if v.len() > n {
        v.drain(..v.len() - n);
    }
}

pub fn truncate(text: &str, n: usize) -> String {
    text.chars().take(n).collect()
}

impl Memory {
    pub fn open(path: PathBuf) -> Self {
        let mut facts: Vec<String> = store::read(&path)
            .and_then(|t| serde_json::from_str::<Vec<serde_json::Value>>(&t).ok())
            .map(|v| v.into_iter().map(|f| f.as_str().map(String::from).unwrap_or_else(|| f.to_string())).collect())
            .unwrap_or_default();
        cap(&mut facts, NOTES_LIMIT);
        Memory { path: Some(path), facts, turns: vec![] }
    }

    pub fn save(&self) {
        if let Some(p) = &self.path {
            let _ = store::keep(p, &serde_json::to_string(&self.facts).unwrap_or_default());
        }
    }

    fn remember(&mut self, fact: String) {
        self.facts.push(fact);
        cap(&mut self.facts, NOTES_LIMIT);
        self.save();
    }

    /// Handles "remember ..." and "forget everything". Only the user's words reach memory.
    pub fn command(&mut self, task: &str) -> Option<String> {
        let text = task.trim();
        if let Some(m) = FOR_APP.captures(text) {
            let app = m[1].trim().to_string();
            self.remember(format!("[{app}] {}", m[2].trim_end_matches('.')));
            return Some(format!("I'll remember that whenever I work in {app}."));
        }
        if let Some(m) = PLAIN.captures(text) {
            self.remember(m[1].trim_end_matches('.').to_string());
            return Some("I'll remember that.".into());
        }
        if FORGET.is_match(text) {
            self.facts.clear();
            self.turns.clear();
            self.save();
            return Some("Forgotten.".into());
        }
        None
    }

    /// Notes for every request; a note for one app ("[Spotify] ...") only while that app is in use.
    pub fn context(&self, app: &str) -> String {
        let here = APP_NAME.replace_all(&app.to_lowercase(), "").into_owned();
        let (mut general, mut notes) = (vec![], vec![]);
        for f in &self.facts {
            match NOTE.captures(f) {
                None => general.push(f.as_str()),
                Some(m) => {
                    let name = m[1].to_lowercase().split_whitespace().collect::<String>();
                    if !here.is_empty() && (here.contains(&name) || name.contains(&here)) {
                        notes.push(m.get(2).unwrap().as_str());
                    }
                }
            }
        }
        let mut parts = vec![];
        if !general.is_empty() {
            parts.push(format!("The user asked you to remember:\n{}", list(&general)));
        }
        if !notes.is_empty() {
            parts.push(format!("Notes for {app} (follow them while you work in it):\n{}", list(&notes)));
        }
        if !self.turns.is_empty() {
            let t: Vec<String> = self.turns.iter().map(|(q, a)| format!("User: {q}\nYou: {a}")).collect();
            parts.push(format!("Earlier in this conversation:\n{}", t.join("\n")));
        }
        parts.join("\n\n")
    }

    pub fn add(&mut self, question: &str, answer: &str) {
        if !answer.is_empty() {
            self.turns.push((question.to_string(), truncate(answer, ANSWER_CHARS)));
            cap(&mut self.turns, TURNS);
        }
    }

    pub fn forget(&mut self, index: usize) {
        if index < self.facts.len() {
            self.facts.remove(index);
            self.save();
        }
    }
}

fn list(items: &[&str]) -> String {
    items.iter().map(|i| format!("- {i}")).collect::<Vec<_>>().join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn remembers_and_forgets() {
        let mut m = Memory::default();
        assert_eq!(m.command("remember that I like short answers.").as_deref(), Some("I'll remember that."));
        assert_eq!(m.command("Remember for Spotify: play on the kitchen speaker").as_deref(), Some("I'll remember that whenever I work in Spotify."));
        assert_eq!(m.facts, vec!["I like short answers", "[Spotify] play on the kitchen speaker"]);
        assert_eq!(m.command("what is this"), None);
        m.add("q", "a");
        assert_eq!(m.command("forget everything").as_deref(), Some("Forgotten."));
        assert!(m.facts.is_empty() && m.turns.is_empty());
    }

    #[test]
    fn app_notes_only_in_that_app() {
        let mut m = Memory::default();
        m.command("remember in Visual Studio Code: use tabs");
        m.command("remember I live in Pune");
        assert!(m.context("Code.exe").contains("use tabs"), "matched loosely: either name in the other");
        assert!(m.context("Visual Studio Code").contains("use tabs"));
        assert!(m.context("visualstudiocode.exe").contains("use tabs"));
        assert!(!m.context("Safari").contains("use tabs"));
        assert!(m.context("").contains("Pune"));
    }

    #[test]
    fn limits() {
        let mut m = Memory::default();
        for i in 0..60 {
            m.command(&format!("remember {i}"));
        }
        assert_eq!(m.facts.len(), 50);
        assert_eq!(m.facts[0], "10");
        for i in 0..10 {
            m.add(&i.to_string(), &"y".repeat(700));
        }
        assert_eq!(m.turns.len(), 6);
        assert_eq!(m.turns[0].1.len(), 600);
    }

    #[test]
    fn saved_to_disk() {
        let dir = std::env::temp_dir().join(format!("dd-mem-{}", std::process::id()));
        let path = dir.join("memory.json");
        let mut m = Memory::open(path.clone());
        m.command("remember x y z");
        assert_eq!(Memory::open(path).facts, vec!["x y z"]);
        let _ = std::fs::remove_dir_all(dir);
    }
}
