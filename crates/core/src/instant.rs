//! Simple requests that need no model (SPEC 5).

use std::sync::LazyLock;

use regex::Regex;

use crate::command::{Arg, Command};

fn re(p: &str) -> Regex {
    Regex::new(&format!("(?i)^(?:{p})$")).unwrap()
}

/// (pattern, Windows keys, Mac keys)
static KEYS: LazyLock<Vec<(Regex, &str, &str)>> = LazyLock::new(|| {
    [
        (r"(go to the )?next tab", "ctrl+tab", "ctrl+tab"),
        (r"(go to the )?previous tab", "ctrl+shift+tab", "ctrl+shift+tab"),
        (r"(open a )?new tab", "ctrl+t", "cmd+t"),
        (r"close (this|the) tab", "ctrl+w", "cmd+w"),
        (r"go back", "alt+left", "cmd+left"),
        (r"go forward", "alt+right", "cmd+right"),
        (r"(refresh|reload)( the page| this page)?", "f5", "cmd+r"),
        (r"zoom in", "ctrl+=", "cmd+="),
        (r"zoom out", "ctrl+-", "cmd+-"),
        (r"(reset|normal) zoom", "ctrl+0", "cmd+0"),
        (r"copy( that| this| it)?", "ctrl+c", "cmd+c"),
        (r"paste( it| that)?", "ctrl+v", "cmd+v"),
        (r"undo( that)?", "ctrl+z", "cmd+z"),
        (r"redo( that)?", "ctrl+y", "cmd+shift+z"),
        (r"select all", "ctrl+a", "cmd+a"),
    ]
    .into_iter()
    .map(|(p, w, m)| (re(p), w, m))
    .collect()
});

static POLITE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)^(please |can you |could you )").unwrap());
static SCROLL: LazyLock<Regex> = LazyLock::new(|| re(r"scroll (up|down)(?: (a bit|a little|a lot|\d{1,3}))?"));
static SCROLL_END: LazyLock<Regex> = LazyLock::new(|| re(r"scroll (?:(up|down) )?(to the top|to the bottom)"));
static AGAIN: LazyLock<Regex> = LazyLock::new(|| re(r"again|more|(a )?(little|bit) more|keep going|once more"));
static PRESS: LazyLock<Regex> = LazyLock::new(|| re(r"press ([\w+=-]+)"));
static TYPE: LazyLock<Regex> = LazyLock::new(|| re(r"type (.+)"));
static WHERE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)\b(in|into|on|at|to)\b").unwrap());
static SITE: LazyLock<Regex> = LazyLock::new(|| re(r"(?:open|go to) (https?://\S+|[\w-]+(?:\.[\w-]+)+(?:/\S*)?)"));
static APP: LazyLock<Regex> = LazyLock::new(|| re(r"open ([A-Za-z][\w ]{1,30})"));
static NOT_APP: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)\b(and|my|the|then|a|an)\b").unwrap());

/// Remembers the last instant scroll, for "again" and "a little more" within 15 seconds.
#[derive(Default)]
pub struct Instant {
    last: Option<(Command, f64)>,
}

impl Instant {
    /// Commands for a request that needs no model; empty when a model is needed. `now` is in seconds.
    pub fn commands(&mut self, task: &str, width: u32, height: u32, mac: bool, now: f64) -> Vec<Command> {
        let trimmed = task.trim().trim_end_matches(['.', '!', '?']);
        let text = POLITE.replace(trimmed, "");
        let text = text.trim();
        let (cx, cy) = ((width / 2) as i64, (height / 2) as i64);
        let scroll = |n: i64| Command::new("scroll", vec![Arg::Int(cx), Arg::Int(cy), Arg::Int(n)]);

        if let Some(m) = SCROLL.captures(text) {
            let amount = m.get(2).map(|a| a.as_str().to_lowercase()).unwrap_or_default();
            let notches = match amount.as_str() {
                "" => 5,
                "a bit" | "a little" => 2,
                "a lot" => 12,
                n => n.parse().unwrap_or(5),
            };
            let up = m[1].eq_ignore_ascii_case("up");
            let cmd = scroll(if up { -notches } else { notches });
            self.last = Some((cmd.clone(), now));
            return vec![cmd];
        }
        if let Some(m) = SCROLL_END.captures(text) {
            let cmd = scroll(if m[2].eq_ignore_ascii_case("to the top") { -100 } else { 100 });
            self.last = Some((cmd.clone(), now));
            return vec![cmd];
        }
        if AGAIN.is_match(text) {
            let Some((last, at)) = self.last.clone() else { return vec![] };
            if now - at >= 15.0 {
                return vec![];
            }
            let lower = text.to_lowercase();
            let cmd = if lower.contains("little") || lower.contains("bit") {
                let n = last.args[2].int();
                scroll((n.abs() / 2).max(1) * n.signum())
            } else {
                last
            };
            self.last = Some((cmd.clone(), now));
            return vec![cmd];
        }
        for (pattern, win, macos) in KEYS.iter() {
            if pattern.is_match(text) {
                return vec![Command::new("press", vec![Arg::Text((if mac { *macos } else { *win }).into())])];
            }
        }
        if let Some(m) = PRESS.captures(text) {
            return vec![Command::new("press", vec![Arg::Text(m[1].to_lowercase())])];
        }
        if let Some(m) = TYPE.captures(text) {
            // "type hello in Notepad" says where, so that one needs the model
            if !WHERE.is_match(&m[1]) {
                return vec![Command::new("type", vec![Arg::Text(m[1].to_string())])];
            }
            return vec![];
        }
        if let Some(m) = SITE.captures(text) {
            let url = if m[1].contains("://") { m[1].to_string() } else { format!("https://{}", &m[1]) };
            return vec![Command::new("open", vec![Arg::Text(url)])];
        }
        if let Some(m) = APP.captures(text) {
            let name = m[1].trim();
            if name.split_whitespace().count() <= 3 && !NOT_APP.is_match(name) {
                return vec![Command::new("launch", vec![Arg::Text(name.to_string())])];
            }
        }
        vec![]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn one(task: &str, mac: bool) -> String {
        let mut i = Instant::default();
        i.commands(task, 1280, 800, mac, 0.0).iter().map(|c| c.to_string()).collect::<Vec<_>>().join("; ")
    }

    #[test]
    fn scrolling() {
        assert_eq!(one("scroll down", false), "scroll 640 400 5");
        assert_eq!(one("Please scroll up a bit.", false), "scroll 640 400 -2");
        assert_eq!(one("scroll down a lot", false), "scroll 640 400 12");
        assert_eq!(one("scroll down 3", false), "scroll 640 400 3");
        assert_eq!(one("scroll to the top", false), "scroll 640 400 -100");
        assert_eq!(one("scroll down to the bottom", false), "scroll 640 400 100");
    }

    #[test]
    fn again_within_fifteen_seconds() {
        let mut i = Instant::default();
        i.commands("scroll down a lot", 100, 100, false, 0.0);
        assert_eq!(i.commands("again", 100, 100, false, 5.0)[0].args[2].int(), 12);
        assert_eq!(i.commands("a little more", 100, 100, false, 6.0)[0].args[2].int(), 6);
        assert!(i.commands("more", 100, 100, false, 30.0).is_empty());
        let mut fresh = Instant::default();
        assert!(fresh.commands("again", 100, 100, false, 0.0).is_empty());
        fresh.commands("scroll up", 100, 100, false, 0.0);
        assert_eq!(fresh.commands("a bit more", 100, 100, false, 1.0)[0].args[2].int(), -2);
    }

    #[test]
    fn keys_per_platform() {
        assert_eq!(one("new tab", false), r#"press "ctrl+t""#);
        assert_eq!(one("new tab", true), r#"press "cmd+t""#);
        assert_eq!(one("redo", true), r#"press "cmd+shift+z""#);
        assert_eq!(one("go back", true), r#"press "cmd+left""#);
        assert_eq!(one("refresh", false), r#"press "f5""#);
        assert_eq!(one("close this tab", false), r#"press "ctrl+w""#);
        assert_eq!(one("press Ctrl+T", false), r#"press "ctrl+t""#);
    }

    #[test]
    fn typing_opening_launching() {
        assert_eq!(one("type hello", false), r#"type "hello""#);
        assert_eq!(one("type hello in Notepad", false), "");
        assert_eq!(one("open example.com", false), r#"open "https://example.com""#);
        assert_eq!(one("go to https://a.org/x", false), r#"open "https://a.org/x""#);
        assert_eq!(one("open calculator", false), r#"launch "calculator""#);
        assert_eq!(one("open the settings", false), "");
        assert_eq!(one("open my mail and reply", false), "");
        assert_eq!(one("what is this", false), "");
    }
}
