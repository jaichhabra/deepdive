//! The command language the model replies in: one command per line (SPEC section 4).

use std::fmt;
use std::sync::LazyLock;

use regex::Regex;

/// One argument: a number (coordinates, counts) or text (labels, keys, addresses).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Arg {
    Int(i64),
    Text(String),
}

impl Arg {
    pub fn int(&self) -> i64 {
        match self {
            Arg::Int(n) => *n,
            Arg::Text(_) => 0,
        }
    }

    pub fn text(&self) -> &str {
        match self {
            Arg::Text(s) => s,
            Arg::Int(_) => "",
        }
    }
}

/// A parsed command. Element commands are renamed: `click #N` is `tap`, `fill #N` is `fill`, `point #N` is `show`,
/// and their first argument is the element number.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Command {
    pub name: String,
    pub args: Vec<Arg>,
}

impl Command {
    pub fn new(name: &str, args: Vec<Arg>) -> Self {
        Command { name: name.to_string(), args }
    }

    pub fn ints(&self) -> Vec<i64> {
        self.args.iter().filter_map(|a| if let Arg::Int(n) = a { Some(*n) } else { None }).collect()
    }

    /// The last argument when it is text and not the only argument: the label of a click or a mark.
    pub fn label(&self) -> &str {
        match self.args.last() {
            Some(Arg::Text(s)) if self.args.len() > 1 => s,
            _ => "",
        }
    }

    pub fn is_drawing(&self) -> bool {
        matches!(self.name.as_str(), "point" | "circle" | "arrow" | "show")
    }

    pub fn is_element(&self) -> bool {
        matches!(self.name.as_str(), "tap" | "fill" | "show")
    }
}

impl fmt::Display for Command {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.name)?;
        for a in &self.args {
            match a {
                Arg::Int(n) => write!(f, " {n}")?,
                Arg::Text(s) => write!(f, " \"{s}\"")?,
            }
        }
        Ok(())
    }
}

/// (min args, max args, how many leading args are integers)
fn shape(name: &str) -> Option<(usize, usize, usize)> {
    Some(match name {
        "launch" => (1, 1, 0),
        "circle" => (3, 4, 3),
        "arrow" => (4, 5, 4),
        "click" => (2, 4, 2),
        "type" => (1, 1, 0),
        "press" => (1, 1, 0),
        "scroll" => (3, 3, 3),
        "drag" => (4, 4, 4),
        "open" => (1, 2, 0),
        "wait" => (1, 1, 1),
        "point" => (2, 3, 2),
        _ => return None,
    })
}

static OPENABLE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?i)^(https?://|spotify:search:[^/\\]+$)").unwrap());
static ELEMENT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^#(\d{1,4})$").unwrap());

/// Shell-like words: quotes group, but backslashes are kept (Windows paths). None for an unclosed quote.
pub fn split(line: &str) -> Option<Vec<String>> {
    let mut out = Vec::new();
    let mut word = String::new();
    let mut in_word = false;
    let mut quote: Option<char> = None;
    for ch in line.chars() {
        match quote {
            Some(q) if ch == q => quote = None,
            Some(_) => word.push(ch),
            None if ch == '"' || ch == '\'' => {
                quote = Some(ch);
                in_word = true;
            }
            None if ch.is_whitespace() => {
                if in_word {
                    out.push(std::mem::take(&mut word));
                    in_word = false;
                }
            }
            None => {
                word.push(ch);
                in_word = true;
            }
        }
    }
    if quote.is_some() {
        return None;
    }
    if in_word {
        out.push(word);
    }
    Some(out)
}

fn number(text: &str) -> Option<i64> {
    let v: f64 = text.trim().parse().ok()?;
    if !v.is_finite() || v.abs() > 1e12 {
        return None;
    }
    Some(v.round() as i64)
}

/// One line of model output -> a command, or None for anything that is not a valid command.
pub fn parse(line: &str) -> Option<Command> {
    let line = line.trim();
    if line.is_empty() || line.starts_with('#') || line.starts_with("```") {
        return None;
    }
    let (head, rest) = match line.split_once(char::is_whitespace) {
        Some((h, r)) => (h, r.trim()),
        None => (line, ""),
    };
    let head_l = head.to_lowercase();
    if (head_l == "say" || head_l == "done") && !rest.is_empty() {
        // Speech is free text: quotes and apostrophes inside it must not break it.
        let mut text = rest;
        if text.len() > 1 && text.starts_with('"') && text.ends_with('"') {
            text = &text[1..text.len() - 1];
        }
        return Some(Command::new(&head_l, vec![Arg::Text(text.replace("\\\"", "\""))]));
    }
    if head_l == "done" {
        return Some(Command::new("done", vec![]));
    }
    let parts = split(line)?;
    let name = parts.first()?.to_lowercase();
    let args = &parts[1..];

    if let Some(m) = args.first().and_then(|a| ELEMENT.captures(a)) {
        let n: i64 = m[1].parse().ok()?;
        return match (name.as_str(), args.len()) {
            ("click", 1) => Some(Command::new("tap", vec![Arg::Int(n)])),
            ("fill", 2) => Some(Command::new("fill", vec![Arg::Int(n), Arg::Text(args[1].replace("\\n", "\n"))])),
            ("point", 1) => Some(Command::new("show", vec![Arg::Int(n)])),
            ("point", 2) => Some(Command::new("show", vec![Arg::Int(n), Arg::Text(args[1].clone())])),
            _ => None,
        };
    }
    let (min, max, ints) = shape(&name)?;
    if args.len() < min || args.len() > max {
        return None;
    }
    let mut out = Vec::with_capacity(args.len());
    for (i, a) in args.iter().enumerate() {
        if i < ints {
            out.push(Arg::Int(number(a)?));
        } else {
            out.push(Arg::Text(a.clone()));
        }
    }
    match name.as_str() {
        "type" => out[0] = Arg::Text(out[0].text().replace("\\n", "\n")),
        "open" if !OPENABLE.is_match(out[0].text()) => return None,
        _ => {}
    }
    Some(Command::new(&name, out))
}

/// Text chunks from a model stream -> complete lines, as soon as each one ends.
#[derive(Default)]
pub struct Lines {
    buf: String,
}

impl Lines {
    pub fn feed(&mut self, chunk: &str) -> Vec<String> {
        self.buf.push_str(chunk);
        let mut out = Vec::new();
        while let Some(i) = self.buf.find('\n') {
            out.push(self.buf[..i].trim_end_matches('\r').to_string());
            self.buf.drain(..=i);
        }
        out
    }

    pub fn finish(&mut self) -> Option<String> {
        let rest = std::mem::take(&mut self.buf);
        (!rest.trim().is_empty()).then_some(rest)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn t(s: &str) -> Arg {
        Arg::Text(s.into())
    }

    #[test]
    fn every_command() {
        assert_eq!(parse(r#"click 10 20 "Search""#), Some(Command::new("click", vec![Arg::Int(10), Arg::Int(20), t("Search")])));
        assert_eq!(parse(r#"click 10 20 "x" right"#).unwrap().args.len(), 4);
        assert_eq!(parse("click 10.6 19.2").unwrap().ints(), vec![11, 19]);
        assert_eq!(parse(r#"type "hi\nthere""#).unwrap().args[0], t("hi\nthere"));
        assert_eq!(parse("press ctrl+l").unwrap().args[0], t("ctrl+l"));
        assert_eq!(parse("scroll 1 2 -3").unwrap().ints(), vec![1, 2, -3]);
        assert_eq!(parse("drag 1 2 3 4").unwrap().ints(), vec![1, 2, 3, 4]);
        assert_eq!(parse(r#"launch "Spotify""#).unwrap().name, "launch");
        assert_eq!(parse("wait 500").unwrap().ints(), vec![500]);
        assert_eq!(parse(r#"circle 1 2 30 "here""#).unwrap().label(), "here");
        assert_eq!(parse("arrow 1 2 3 4").unwrap().ints().len(), 4);
        assert_eq!(parse(r#"point 5 6 "a""#).unwrap().label(), "a");
        assert_eq!(parse("done").unwrap(), Command::new("done", vec![]));
        assert_eq!(parse(r#"done "all set""#).unwrap().args[0], t("all set"));
    }

    #[test]
    fn elements() {
        assert_eq!(parse("click #3"), Some(Command::new("tap", vec![Arg::Int(3)])));
        assert_eq!(parse(r#"fill #2 "abc\n""#), Some(Command::new("fill", vec![Arg::Int(2), t("abc\n")])));
        assert_eq!(parse(r#"point #4 "here""#), Some(Command::new("show", vec![Arg::Int(4), t("here")])));
        assert_eq!(parse("fill #2"), None);
        assert_eq!(parse(r#"click #2 "x""#), None);
    }

    #[test]
    fn speech_is_free_text() {
        assert_eq!(parse(r#"say "It's "big" here""#).unwrap().args[0], t(r#"It's "big" here"#));
        assert_eq!(parse(r#"say He said \"hi\""#).unwrap().args[0], t(r#"He said "hi""#));
        assert_eq!(parse("SAY hello").unwrap().name, "say");
    }

    #[test]
    fn backslashes_survive() {
        assert_eq!(parse(r#"type "C:\Users\me""#).unwrap().args[0], t(r"C:\Users\me"));
    }

    #[test]
    fn rejects() {
        for bad in ["", "# note", "```", "click 1", "click a b", "scroll 1 2", "wait", "frobnicate 1", r#"type "open"#,
            r#"open "file:///etc/passwd""#, r#"open "javascript:alert(1)""#, r#"open "spotify:search:a/b""#, "click 1 2 3 4 5"]
        {
            assert_eq!(parse(bad), None, "{bad}");
        }
        assert!(parse(r#"open "https://example.com""#).is_some());
        assert!(parse(r#"open "spotify:search:song artist""#).is_some());
        assert!(parse(r#"open "https://x.com" "chrome""#).is_some());
    }

    #[test]
    fn display_round_trips() {
        let c = parse(r#"click 1 2 "Go""#).unwrap();
        assert_eq!(c.to_string(), r#"click 1 2 "Go""#);
        assert_eq!(parse(&c.to_string()), Some(c));
    }

    #[test]
    fn lines_split_as_they_arrive() {
        let mut l = Lines::default();
        assert!(l.feed("say hel").is_empty());
        assert_eq!(l.feed("lo\r\ndone\nwa"), vec!["say hello", "done"]);
        assert_eq!(l.finish().as_deref(), Some("wa"));
    }
}
