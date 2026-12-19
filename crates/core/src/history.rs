//! Past questions and answers, kept in one file on this computer. Pictures are never kept (SPEC 9).

use std::path::PathBuf;

use serde::{Deserialize, Serialize};

use crate::store;

pub const LIMIT: usize = 200;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Entry {
    pub at: i64,
    pub mode: String,
    pub q: String,
    pub a: String,
}

pub struct History {
    path: PathBuf,
    pub items: Vec<Entry>,
}

impl History {
    pub fn open(path: PathBuf) -> Self {
        let items = store::read(&path).and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        History { path, items }
    }

    fn save(&self) -> std::io::Result<()> {
        store::keep(&self.path, &serde_json::to_string(&self.items).unwrap_or_default())
    }

    pub fn add(&mut self, at: i64, mode: &str, question: &str, answer: &str) -> std::io::Result<()> {
        if answer.is_empty() {
            return Ok(());
        }
        self.items.push(Entry { at, mode: mode.into(), q: question.into(), a: answer.into() });
        if self.items.len() > LIMIT {
            self.items.drain(..self.items.len() - LIMIT);
        }
        self.save()
    }

    pub fn remove(&mut self, at: i64, question: &str) {
        self.items.retain(|i| !(i.at == at && i.q == question));
        let _ = self.save();
    }

    pub fn clear(&mut self) {
        self.items.clear();
        let _ = std::fs::remove_file(&self.path);
    }

    pub fn newest_first(&self) -> Vec<Entry> {
        self.items.iter().rev().cloned().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_two_hundred_and_clears() {
        let dir = std::env::temp_dir().join(format!("dd-hist-{}", std::process::id()));
        let path = dir.join("history.json");
        let mut h = History::open(path.clone());
        for i in 0..210 {
            h.add(i, "ask", &format!("q{i}"), "a").unwrap();
        }
        h.add(999, "ask", "no answer", "").unwrap();
        let again = History::open(path.clone());
        assert_eq!(again.items.len(), 200);
        assert_eq!(again.items[0].q, "q10");
        assert_eq!(again.newest_first()[0].q, "q209");
        h.remove(209, "q209");
        assert_eq!(History::open(path.clone()).items.len(), 199);
        h.clear();
        assert!(!path.exists());
        std::fs::write(&path, "not json").unwrap();
        assert!(History::open(path).items.is_empty());
        let _ = std::fs::remove_dir_all(dir);
    }
}
