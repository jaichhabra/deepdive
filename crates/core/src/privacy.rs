//! The user's block list: apps and websites Deepdive must not see or touch (SPEC 6.2).

use std::sync::LazyLock;

use regex::Regex;

/// Applied in order: the scheme, then www., then any path, then .exe / .app.
static STRIP: LazyLock<[Regex; 4]> =
    LazyLock::new(|| [r"^https?://", r"^www\.", r"/.*$", r"\.(exe|app)$"].map(|p| Regex::new(p).unwrap()));
static SITE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(?:[\w-]+\.)*?([\w-]{4,})\.(?:com|org|net|io|in|co\.in|co\.uk|co|app|ai)$").unwrap()
});
static GAPS: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"[\s_-]+").unwrap());

/// One entry per line (or comma). A web address also matches by its name: paypal.com -> paypal.
pub fn terms(text: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut push = |t: String| {
        if !out.contains(&t) {
            out.push(t);
        }
    };
    for raw in text.split(['\n', ',']) {
        let mut term = raw.trim().to_lowercase();
        for p in STRIP.iter() {
            term = p.replace(&term, "").into_owned();
        }
        if term.is_empty() {
            continue;
        }
        let name = SITE.captures(&term).map(|m| m[1].to_string());
        push(term);
        if let Some(n) = name {
            push(n);
        }
    }
    out
}

fn is_word(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

fn whole_word(text: &str, term: &str) -> bool {
    let mut from = 0;
    while let Some(i) = text[from..].find(term) {
        let start = from + i;
        let end = start + term.len();
        let before = text[..start].chars().next_back();
        let after = text[end..].chars().next();
        if !before.is_some_and(is_word) && !after.is_some_and(is_word) {
            return true;
        }
        from = start + text[start..].chars().next().map_or(1, char::len_utf8);
    }
    false
}

/// The entry that covers this window title or app name, or None.
pub fn matches<'a>(text: &str, blocked: &'a [String]) -> Option<&'a str> {
    let text = text.to_lowercase();
    let squeezed = GAPS.replace_all(&text, "");
    blocked.iter().map(String::as_str).find(|term| {
        if term.chars().count() < 4 {
            whole_word(&text, term) // short words only as whole words, so "x" is not everywhere
        } else {
            // "HDFC Bank" also covers hdfcbank
            text.contains(term) || squeezed.contains(GAPS.replace_all(term, "").as_ref())
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalises() {
        assert_eq!(terms("https://www.PayPal.com/signin, Bank\n\n1Password.app"), vec!["paypal.com", "paypal", "bank", "1password"]);
        assert_eq!(terms("hdfcbank.co.in"), vec!["hdfcbank.co.in", "hdfcbank"]);
        assert_eq!(terms("x.com"), vec!["x.com"]);
        assert_eq!(terms("Signal.exe"), vec!["signal"]);
    }

    #[test]
    fn matching() {
        let t = terms("HDFC Bank, x, paypal.com");
        assert_eq!(matches("Welcome - hdfcbank.com", &t), Some("hdfc bank"));
        assert_eq!(matches("HDFC_Bank NetBanking", &t), Some("hdfc bank"));
        assert_eq!(matches("Log in to your PayPal account", &t), Some("paypal"));
        assert_eq!(matches("Firefox", &t), None, "x only as a whole word");
        assert_eq!(matches("Home / X", &t), Some("x"));
        assert_eq!(matches("Notes", &[]), None);
    }
}
