//! "Claude Code" as a provider: requests go to the `claude` program on this computer, which sees and uses the screen
//! only through Deepdive's own agent server (`deepdive --mcp`, SPEC 13), so the same rules hold: block list, share
//! one app, practice mode, asking before risky steps, Esc twice. Its replies are shown in the chat as they come.

use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};
use std::sync::mpsc::{channel, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use deepdive_core::settings::Settings;
use serde_json::{json, Value};

use crate::controller::Controller;

pub const NAME: &str = "Claude Code (this computer)";
/// Where the app keeps its windows' places for the agent server it starts, so they are blacked out of its pictures.
pub const OWN_ENV: &str = "DEEPDIVE_OWN_WINDOWS";

static SESSION: Mutex<Option<String>> = Mutex::new(None);
static RUNNING: AtomicBool = AtomicBool::new(false);

pub fn is(provider: &str) -> bool {
    provider == NAME
}

pub fn running() -> bool {
    RUNNING.load(SeqCst)
}

/// A new chat starts a new Claude Code conversation.
pub fn forget() {
    SESSION.lock().unwrap().take();
}

pub fn own_file() -> PathBuf {
    crate::controller::home().join("own.json")
}

/// Apps started from the Dock or Explorer don't get the shell's PATH, so the usual install places are tried too.
fn places() -> Vec<PathBuf> {
    let mut dirs: Vec<PathBuf> =
        std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    if let Some(home) = dirs::home_dir() {
        dirs.push(home.join(".local/bin"));
        dirs.push(home.join(".claude/local"));
        dirs.push(home.join(".npm-global/bin"));
        dirs.push(home.join("AppData/Roaming/npm"));
    }
    dirs.push("/opt/homebrew/bin".into());
    dirs.push("/usr/local/bin".into());
    dirs
}

pub fn find() -> Option<PathBuf> {
    let names: &[&str] = if cfg!(windows) { &["claude.exe", "claude.cmd"] } else { &["claude"] };
    places().iter().flat_map(|d| names.iter().map(move |n| d.join(n))).find(|p| p.is_file())
}

fn rules(s: &Settings) -> String {
    let mut text = String::from(
        "You are Deepdive, a helper on the user's own computer. You see and use their screen only through the \
         deepdive tools: look first, then one step at a time, and look again after each step. Numbers and \
         coordinates are valid until the next look. Answer in a few short, plain sentences, without Markdown. ",
    );
    text.push_str(if s.mode == "do" {
        "Do what the user asks with act. The user must allow risky steps on their own screen; if they refuse, stop and say so."
    } else {
        "Only look and point: don't do things on the screen yourself. Explain the steps, and point at where to click."
    });
    let mine: String = s.instructions.chars().take(4000).collect();
    if !mine.trim().is_empty() {
        text.push_str("\n\nThe user's own instructions:\n");
        text.push_str(&mine);
    }
    text
}

pub fn args(task: &str, s: &Settings, me: &Path, session: Option<&str>) -> Vec<String> {
    let servers = json!({"mcpServers": {"deepdive": {"command": me, "args": ["--mcp"]}}});
    let mut tools = vec!["mcp__deepdive__look", "mcp__deepdive__point"];
    if s.mode == "do" {
        tools.push("mcp__deepdive__act");
    }
    let mut a: Vec<String> = [
        "-p",
        task,
        "--output-format",
        "stream-json",
        "--verbose",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--tools",
        "",
        "--mcp-config",
    ]
    .iter()
    .map(|x| x.to_string())
    .collect();
    a.push(servers.to_string());
    a.push("--allowedTools".into());
    a.push(tools.join(","));
    if s.mode != "do" {
        a.extend(["--disallowedTools".into(), "mcp__deepdive__act".into()]);
    }
    a.extend(["--append-system-prompt".into(), rules(s)]);
    if !s.model.trim().is_empty() {
        a.extend(["--model".into(), s.model.trim().to_string()]);
    }
    if let Some(id) = session {
        a.extend(["--resume".into(), id.to_string()]);
    }
    a
}

/// What one line of Claude Code's stream means for the chat.
#[derive(Debug, PartialEq)]
pub enum Line {
    Session(String),
    Say(String),
    Action(String),
    Done,
    Failed(String),
    Nothing,
}

pub fn read(line: &str) -> Vec<Line> {
    let Ok(v) = serde_json::from_str::<Value>(line) else {
        return vec![];
    };
    let mut out = vec![];
    if let Some(id) = v["session_id"].as_str() {
        if v["type"] == "system" && v["subtype"] == "init" {
            out.push(Line::Session(id.to_string()));
        }
    }
    match v["type"].as_str() {
        Some("assistant") => {
            for block in v["message"]["content"].as_array().into_iter().flatten() {
                match block["type"].as_str() {
                    Some("text") => {
                        let t = block["text"].as_str().unwrap_or("").trim();
                        if !t.is_empty() {
                            out.push(Line::Say(t.to_string()));
                        }
                    }
                    Some("tool_use") => out.push(Line::Action(describe(&block["name"], &block["input"]))),
                    _ => {}
                }
            }
        }
        Some("result") => {
            if let Some(id) = v["session_id"].as_str() {
                out.push(Line::Session(id.to_string()));
            }
            if v["is_error"] == true || v["subtype"].as_str().is_some_and(|s| s != "success") {
                let why = v["result"]
                    .as_str()
                    .filter(|t| !t.trim().is_empty())
                    .unwrap_or("Claude Code stopped with an error.");
                out.push(Line::Failed(why.trim().to_string()));
            } else {
                out.push(Line::Done);
            }
        }
        _ => {}
    }
    if out.is_empty() {
        out.push(Line::Nothing);
    }
    out
}

fn describe(name: &Value, input: &Value) -> String {
    let name = name.as_str().unwrap_or("").trim_start_matches("mcp__deepdive__");
    match name {
        "look" => "Looking at the screen".into(),
        "act" => input["command"].as_str().unwrap_or("a step").to_string(),
        "point" => match input["label"].as_str() {
            Some(l) if !l.is_empty() => format!("Pointing at {l}"),
            _ => "Pointing".into(),
        },
        other => other.to_string(),
    }
}

/// A plain explanation for what Claude Code wrote when it couldn't start.
fn explain(text: &str) -> String {
    let lower = text.to_lowercase();
    if lower.contains("login") || lower.contains("log in") || lower.contains("not logged") || lower.contains("api key")
    {
        return "Claude Code isn't signed in. Open a terminal, run claude once and sign in, then ask again.".into();
    }
    text.lines().rfind(|l| !l.trim().is_empty()).unwrap_or("Claude Code stopped with an error.").to_string()
}

fn kill(child: &mut Child) {
    let _ = child.kill();
    let _ = child.wait();
}

/// One request. Ok(false) means it was stopped.
pub fn run(c: &Arc<Controller>, task: &str) -> Result<bool, String> {
    let Some(claude) = find() else {
        return Err("Claude Code isn't installed on this computer. Install it from claude.com/claude-code, sign in once in a terminal, then ask again.".into());
    };
    let me = std::env::current_exe().map_err(|e| e.to_string())?;
    let s = c.s();
    let session = SESSION.lock().unwrap().clone();
    let dir = crate::controller::home().join("claude-code"); // no project files of the user's are read from here
    let _ = std::fs::create_dir_all(&dir);
    let mut path = places();
    path.insert(0, claude.parent().unwrap_or(Path::new(".")).to_path_buf());
    let mut cmd = Command::new(&claude);
    cmd.args(args(task, &s, &me, session.as_deref()))
        .current_dir(&dir)
        .env("PATH", std::env::join_paths(path).unwrap_or_default())
        .env(OWN_ENV, own_file())
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // no console window
    }
    RUNNING.store(true, SeqCst);
    let _running = Reset;
    let mut child = cmd.spawn().map_err(|e| format!("Claude Code could not start: {e}"))?;
    let (tx, rx) = channel();
    let out = child.stdout.take().unwrap();
    std::thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            if tx.send(line).is_err() {
                break;
            }
        }
    });
    let mut err = child.stderr.take().unwrap();
    let errors = std::thread::spawn(move || {
        let mut text = String::new();
        let _ = err.read_to_string(&mut text);
        text
    });
    let mut failed: Option<String> = None;
    let mut finished = false;
    loop {
        if c.stop_flag.is_set() {
            kill(&mut child);
            return Ok(false);
        }
        match rx.recv_timeout(Duration::from_millis(100)) {
            Ok(line) => {
                for l in read(&line) {
                    match l {
                        Line::Session(id) => *SESSION.lock().unwrap() = Some(id),
                        Line::Say(t) => c.agent_log("say", &t),
                        Line::Action(t) => c.agent_log("action", &t),
                        Line::Done => finished = true,
                        Line::Failed(t) => failed = Some(t),
                        Line::Nothing => {}
                    }
                }
            }
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => break,
        }
    }
    let status = child.wait().map_err(|e| e.to_string())?;
    let stderr = errors.join().unwrap_or_default();
    if let Some(why) = failed {
        if session.is_some() && why.to_lowercase().contains("no conversation found") {
            forget(); // it was cleared on the other side: start again
            return run(c, task);
        }
        return Err(explain(&why));
    }
    if !finished && !status.success() {
        return Err(explain(&stderr));
    }
    Ok(true)
}

struct Reset;

impl Drop for Reset {
    fn drop(&mut self) {
        RUNNING.store(false, SeqCst);
        let _ = std::fs::remove_file(own_file());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn settings(mode: &str) -> Settings {
        Settings { mode: mode.into(), ..Default::default() }
    }

    #[test]
    fn asking_can_only_look_and_point() {
        let a = args("where is wifi?", &settings("ask"), Path::new("/x/deepdive"), None);
        let at = a.iter().position(|x| x == "--allowedTools").unwrap();
        assert_eq!(a[at + 1], "mcp__deepdive__look,mcp__deepdive__point");
        assert!(a.windows(2).any(|w| w[0] == "--disallowedTools" && w[1] == "mcp__deepdive__act"));
        let at = a.iter().position(|x| x == "--tools").unwrap();
        assert_eq!(a[at + 1], "", "no shell, files or web: only the screen");
        let config: Value = serde_json::from_str(&a[a.iter().position(|x| x == "--mcp-config").unwrap() + 1]).unwrap();
        assert_eq!(config["mcpServers"]["deepdive"]["args"], json!(["--mcp"]));
        assert_eq!(config["mcpServers"]["deepdive"]["command"], "/x/deepdive");
        assert!(!a.contains(&"--resume".to_string()));
    }

    #[test]
    fn doing_can_act_and_goes_on_with_the_chat() {
        let mut s = settings("do");
        s.model = "sonnet".into();
        let a = args("turn on wifi", &s, Path::new("/x/deepdive"), Some("abc"));
        assert!(a.iter().any(|x| x.ends_with("mcp__deepdive__act") && x.contains("look")));
        assert!(!a.contains(&"--disallowedTools".to_string()));
        assert!(a.windows(2).any(|w| w[0] == "--resume" && w[1] == "abc"));
        assert!(a.windows(2).any(|w| w[0] == "--model" && w[1] == "sonnet"));
    }

    #[test]
    fn reads_the_stream() {
        let init = r#"{"type":"system","subtype":"init","session_id":"s1","tools":[]}"#;
        assert_eq!(read(init), vec![Line::Session("s1".into())]);
        let said = r#"{"type":"assistant","message":{"content":[{"type":"text","text":" It's at the top. "},
            {"type":"tool_use","name":"mcp__deepdive__point","input":{"element":3,"label":"Wi-Fi"}},
            {"type":"tool_use","name":"mcp__deepdive__act","input":{"command":"click #3"}}]}}"#
            .replace('\n', "");
        assert_eq!(
            read(&said),
            vec![
                Line::Say("It's at the top.".into()),
                Line::Action("Pointing at Wi-Fi".into()),
                Line::Action("click #3".into())
            ]
        );
        let ok = r#"{"type":"result","subtype":"success","is_error":false,"result":"hi","session_id":"s1"}"#;
        assert_eq!(read(ok), vec![Line::Session("s1".into()), Line::Done]);
        let bad = r#"{"type":"result","subtype":"success","is_error":true,"result":"Not logged in · Please run /login","session_id":"s1"}"#;
        assert_eq!(read(bad)[1], Line::Failed("Not logged in · Please run /login".into()));
        assert_eq!(
            explain("Not logged in · Please run /login"),
            "Claude Code isn't signed in. Open a terminal, run claude once and sign in, then ask again."
        );
        assert_eq!(read("not json"), vec![]);
        assert_eq!(read(r#"{"type":"rate_limit_event"}"#), vec![Line::Nothing]);
    }
}
