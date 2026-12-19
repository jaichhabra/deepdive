//! `deepdive --doctor` (SPEC 12): is everything ready? One line per check, saying what is fine or what to do.
//! It looks at the screen once (the picture stays in memory and is thrown away), never clicks or types, and only
//! says whether a key is saved, never the key itself.

use cpal::traits::{DeviceTrait, HostTrait};
use deepdive_core::desk::Desk;
use deepdive_core::errors::explain;
use deepdive_core::settings::Settings;

use crate::controller::home;
use crate::platform::{self, Permissions};
use crate::{keys, models, stt};

/// (ok, what, detail). ok: Some(true), Some(false), or None for information.
type Check = (Option<bool>, &'static str, String);

pub fn checks() -> Vec<Check> {
    let mut out: Vec<Check> =
        vec![(None, "Deepdive", format!("{} on {} {}", env!("CARGO_PKG_VERSION"), std::env::consts::OS, std::env::consts::ARCH))];
    let s = Settings::load(&home().join("settings.json"));

    let os = platform::get();
    let missing = os.missing();
    if !missing.is_empty() {
        let pane = if cfg!(target_os = "macos") { " in System Settings > Privacy & Security" } else { "" };
        out.push((Some(false), "Permissions", format!("Allow {}{pane}, then start Deepdive again.", missing.join(" and "))));
    }
    let mut desk = Desk::new(os.clone());
    match desk.capture() {
        Ok(shot) => {
            out.push((Some(true), "Seeing the screen", format!("works ({}x{} picture)", shot.width, shot.height)));
            let found = desk.elements(shot.width, shot.height).len();
            out.push((Some(true), "Reading buttons and fields", format!("works ({found} in the window in front)")));
        }
        Err(e) => out.push((Some(false), "Seeing the screen", format!("failed: {e}"))),
    }

    let default_model = models::provider(&s.provider).map(|p| p.1).unwrap_or("");
    let model = if s.model.is_empty() { default_model.to_string() } else { s.model.clone() };
    out.push((None, "Model", if model.is_empty() { s.provider.clone() } else { format!("{}, {model}", s.provider) }));
    let env = models::provider(&s.provider).map(|p| p.3).unwrap_or("");
    let saved = if s.remember_key { keys::get(&s.provider) } else { String::new() };
    let key = models::key_or_env(&s.provider, &saved);
    if crate::claude_code::is(&s.provider) {
        out.push(match crate::claude_code::find() {
            Some(p) => (Some(true), "Claude Code", format!("found at {}", p.display())),
            None => (Some(false), "Claude Code", "not installed. Install it, and sign in once in a terminal.".into()),
        });
    } else if s.provider.starts_with("Demo") {
        out.push((Some(false), "Key", "Demo mode only pretends. Choose a model and add its key in Settings.".into()));
    } else if !env.is_empty() && key.is_empty() {
        out.push((Some(false), "Key", format!("none saved for {}. Paste it in Settings and turn on Remember.", s.provider)));
    } else {
        match models::available(&s.provider, &key) {
            Ok(found) => {
                let ok = model.is_empty() || found.is_empty() || found.contains(&model);
                let detail = if ok {
                    format!("{} answered ({} models)", s.provider, found.len())
                } else {
                    format!("{} answered, but {model} isn't one of your models. Pick another in Settings.", s.provider)
                };
                out.push((Some(ok), "Key and model", detail));
            }
            Err(e) => out.push((Some(false), "Key and model", explain(&e, &s.provider))),
        }
    }

    let mode = format!("{}{}", s.mode[..1].to_uppercase(), &s.mode[1..]);
    let acts = if s.live { "acts for real" } else { "practice: shows steps, doesn't act" };
    let asks = if s.ask { "asks before every step" } else { "asks before risky steps" };
    out.push((None, "Mode", format!("{mode}; {acts}; {asks}")));
    let blocked = s.blocked.lines().filter(|l| !l.trim().is_empty()).count();
    out.push((None, "Block list", if blocked > 0 { format!("{blocked} apps or sites") } else { "empty".into() }));

    match cpal::default_host().default_input_device() {
        Some(d) => {
            let name = d.description().map(|d| d.name().to_string()).unwrap_or_else(|_| "found".into());
            out.push((Some(true), "Microphone", name));
        }
        None => out.push((Some(false), "Microphone", "none found, so you'll need to type".into())),
    }
    let stt = if s.provider == "OpenAI" && !key.is_empty() {
        "OpenAI turns your words into text".to_string()
    } else if stt::downloaded() {
        "ready, works offline".to_string()
    } else {
        "downloads about 140 MB the first time you talk".to_string()
    };
    out.push((Some(true), "Speech to text", stt));

    if let Ok(log) = std::fs::read_to_string(home().join("deepdive.log")) {
        if !log.trim().is_empty() {
            out.push((Some(false), "Last run", "ended with an error. The details are in .deepdive/deepdive.log".into()));
        }
    }
    out
}

pub fn report(checks: &[Check]) -> String {
    let mut lines: Vec<String> = checks
        .iter()
        .map(|(ok, what, detail)| {
            let mark = match ok {
                None => "  ",
                Some(true) => "OK",
                Some(false) => "!!",
            };
            format!("{mark}  {what}: {detail}")
        })
        .collect();
    let problems = checks.iter().filter(|c| c.0 == Some(false)).count();
    lines.push(String::new());
    lines.push(match problems {
        0 => "Everything looks ready.".into(),
        1 => "1 thing to fix (marked !!).".into(),
        n => format!("{n} things to fix (marked !!)."),
    });
    lines.join("\n")
}

pub fn main() {
    let text = report(&checks());
    println!("{text}");
    #[cfg(target_os = "windows")]
    crate::platform::windows::message_box(&text, "Deepdive check"); // the installed app has no console
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn report_counts_problems() {
        let r = report(&[(None, "Model", "Claude".into()), (Some(false), "Key", "none".into()), (Some(true), "Mic", "ok".into())]);
        assert!(r.contains("    Model: Claude"));
        assert!(r.contains("!!  Key: none"));
        assert!(r.ends_with("1 thing to fix (marked !!)."));
        assert!(report(&[]).ends_with("Everything looks ready."));
    }
}
