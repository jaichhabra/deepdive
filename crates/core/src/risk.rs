//! What needs the user's approval (SPEC 8.2). Labels come from the model, so this is a safety net, and the
//! accessibility service's real name for a spot is checked too.

use std::sync::LazyLock;

use regex::Regex;

use crate::command::Command;
use crate::element::Element;

static RISKY: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(send|delete|remove|erase|format|pay|buy|purchase|order|checkout|submit|post|publish|share|transfer|confirm|accept|agree|install|uninstall|sign ?in|log ?in|password|empty|discard|reset|close|quit|exit|ok|yes)\b",
    )
    .unwrap()
});

/// Even with "allow the rest" or a call's permission on, these still ask: money, sending, deleting, signing in.
static SERIOUS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r#"(?i)^(clicks|presses) "[^"]*\b(send|delete|remove|erase|format|pay|buy|purchase|order|checkout|post|publish|share|transfer|install|uninstall|sign ?in|log ?in|password|empty|discard)\b"#,
    )
    .unwrap()
});

pub static BROWSER: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)\b(chrome|edge|firefox|brave|opera|safari|arc)\b").unwrap());

const RISKY_KEYS: [&str; 5] = ["enter", "return", "delete", "del", "backspace"];
const RISKY_COMBOS: [&[&str]; 5] = [&["alt", "f4"], &["cmd", "q"], &["ctrl", "w"], &["cmd", "w"], &["win", "r"]];

pub fn risky_name(name: &str) -> bool {
    RISKY.is_match(name)
}

/// Why a coordinate command needs approval, or None.
pub fn risk(cmd: &Command) -> Option<String> {
    let a = &cmd.args;
    match cmd.name.as_str() {
        "click" => {
            let label = a.get(2).map(|x| x.text()).unwrap_or("");
            if label.is_empty() || label == "right" || label == "double" {
                Some("clicks something it did not name".into())
            } else if risky_name(label) {
                Some(format!("clicks \"{label}\""))
            } else {
                None
            }
        }
        "press" => {
            let keys = a[0].text().to_lowercase();
            let keys: Vec<&str> = keys.split('+').collect();
            let last = keys.last().copied().unwrap_or("");
            (RISKY_KEYS.contains(&last) || RISKY_COMBOS.iter().any(|c| *c == keys.as_slice()))
                .then(|| format!("presses {}", a[0].text()))
        }
        "type" if a[0].text().contains('\n') => Some("types and presses Enter".into()),
        "open" => Some("opens a web address".into()),
        "drag" => Some("drags something".into()),
        "launch" => Some(format!("opens {}", a[0].text())),
        _ => None,
    }
}

/// The same for a listed element, whose name comes from the app and not from the model.
pub fn element_risk(cmd: &str, el: &Element, text: &str) -> Option<String> {
    if cmd == "fill" {
        if text.contains('\n') {
            return Some("types and presses Enter".into());
        }
        return el.has_text.then(|| format!("replaces the text in {el}"));
    }
    if el.name.is_empty() {
        return Some("presses something without a name".into());
    }
    risky_name(&el.name).then(|| format!("presses \"{}\"", el.name))
}

/// A step that still asks when the user said to stop asking: one that spends, sends, deletes or signs in.
pub fn serious(why: Option<&str>) -> bool {
    why.is_some_and(|w| SERIOUS.is_match(w))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::command::parse;

    fn r(line: &str) -> Option<String> {
        risk(&parse(line).unwrap())
    }

    #[test]
    fn every_risky_word() {
        for w in ["send", "delete", "remove", "erase", "format", "pay", "buy", "purchase", "order", "checkout", "submit",
            "post", "publish", "share", "transfer", "confirm", "accept", "agree", "install", "uninstall", "sign in",
            "signin", "log in", "password", "empty", "discard", "reset", "close", "quit", "exit", "ok", "yes"]
        {
            assert!(r(&format!(r#"click 1 1 "{w} now""#)).is_some(), "{w}");
        }
        assert!(r(r#"click 1 1 "Search""#).is_none());
        assert!(r(r#"click 1 1 "Okay""#).is_none(), "whole words only");
        assert!(r("click 1 1").is_some());
        assert!(r("click 1 1 right").is_some());
    }

    #[test]
    fn keys_and_others() {
        for k in ["enter", "ctrl+return", "delete", "del", "backspace", "alt+f4", "cmd+q", "ctrl+w", "cmd+w", "win+r"] {
            assert!(r(&format!("press {k}")).is_some(), "{k}");
        }
        for k in ["ctrl+l", "tab", "cmd+t", "win"] {
            assert!(r(&format!("press {k}")).is_none(), "{k}");
        }
        assert!(r(r#"type "hi\n""#).is_some());
        assert!(r(r#"type "hi""#).is_none());
        assert!(r(r#"open "https://a.com""#).is_some());
        assert!(r(r#"launch "Notes""#).is_some());
        assert!(r("drag 1 2 3 4").is_some());
        assert!(r("scroll 1 2 3").is_none());
        assert!(r("wait 100").is_none());
    }

    #[test]
    fn serious_versus_routine() {
        assert!(serious(Some(r#"clicks "Send message""#)));
        assert!(serious(Some(r#"presses "Buy now""#)));
        assert!(!serious(Some(r#"clicks "Close""#)));
        assert!(!serious(Some("opens a web address")));
        assert!(!serious(Some("presses enter")));
        assert!(!serious(None));
    }

    #[test]
    fn elements() {
        let mut el = Element::test("button", "Delete", false);
        assert_eq!(element_risk("tap", &el, "").as_deref(), Some(r#"presses "Delete""#));
        el.name = "Search".into();
        assert_eq!(element_risk("tap", &el, ""), None);
        el.name.clear();
        assert!(element_risk("tap", &el, "").is_some());
        let field = Element::test("field", "Name", true);
        assert!(element_risk("fill", &field, "x").is_some());
        let empty = Element::test("field", "Name", false);
        assert!(element_risk("fill", &empty, "x").is_none());
        assert!(element_risk("fill", &empty, "x\n").is_some());
    }
}
